// The page's database as the test's own process keeps it: every read and write is a call
// of a function the test exposes, so the documents outlive a reload of the page. As the
// real one does, it shows the page its own writes before they are stored, takes them back
// when they fail, hands out frozen documents and ends a listener at its first error.
{
  const POLL_MILLISECONDS = 20;
  const listeners = new Set();
  const answers = new Map();
  const pendingWrites = new Set();

  const wait = () => new Promise((resume) => setTimeout(resume, POLL_MILLISECONDS));
  const refuse = (code) => { throw { code, message: code }; };
  const isObject = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
  const frozen = (value) => {
    if (value !== null && typeof value === "object") Object.values(Object.freeze(value)).forEach(frozen);
    return value;
  };
  const merged = (base, change) => {
    const result = { ...base };
    for (const [name, value] of Object.entries(change)) {
      result[name] = isObject(value) && isObject(result[name]) ? merged(result[name], value) : value;
    }
    return result;
  };

  const show = ({ collection, onNext }) => {
    const writes = [...pendingWrites].filter(({ path }) => path.startsWith(`${collection}/`));
    const answer = answers.get(collection) ?? (writes.length ? { documents: {}, isFromCache: true } : null);
    if (!answer) return;
    const documents = new Map(Object.entries(structuredClone(answer.documents)));
    for (const { kind, path, body } of writes) {
      const id = path.split("/")[1];
      if (kind === "delete") documents.delete(id);
      else documents.set(id, structuredClone(kind === "set" ? body : merged(documents.get(id) ?? {}, body)));
    }
    const metadata = { fromCache: answer.isFromCache, hasPendingWrites: writes.length > 0 };
    const docs = [...documents].map(([id, body]) => ({ id, exists: true, data: () => frozen(body), metadata }));
    onNext(Object.freeze({ docs, size: docs.length, empty: !docs.length, metadata }));
  };

  const deliver = async (listener) => {
    const { refusal, ...answer } = await window.readFakeCollection(listener.collection);
    if (!listeners.has(listener)) return;
    if (refusal) {
      listeners.delete(listener);
      listener.onError({ code: refusal, message: refusal });
      return;
    }
    answers.set(listener.collection, answer);
    show(listener);
  };

  const showWritesOf = (path) => {
    for (const listener of listeners) if (path.startsWith(`${listener.collection}/`)) show(listener);
  };

  const write = async (kind, path, body) => {
    const pendingWrite = { kind, path, body };
    pendingWrites.add(pendingWrite);
    showWritesOf(path);
    await window.startFakeWrite(path);
    while (await window.areFakeWritesHeld()) await wait();
    const refusal = await window.finishFakeWrite(kind, path, body ?? null);
    pendingWrites.delete(pendingWrite);
    if (refusal) {
      showWritesOf(path);
      refuse(refusal);
    }
    await Promise.all([...listeners].map(deliver));
  };

  const read = async (path) => {
    while (await window.areFakeReadsHeld()) await wait();
    const { body, isFromCache, refusal } = await window.readFakeDocument(path);
    if (refusal) refuse(refusal);
    const metadata = { fromCache: isFromCache, hasPendingWrites: false };
    return { id: path.split("/")[1], exists: body !== null, data: () => frozen(body ?? undefined), metadata };
  };

  const acquire = async (path, { holder, ttlMs }) => {
    const { isAcquired, refusal } = await window.leaseFakeDocument(path, holder, ttlMs);
    if (refusal) refuse(refusal);
    return { acquired: isAcquired };
  };

  window.deliverFakeDatabase = () => Promise.all([...listeners].map(deliver));

  const database = {
    collection: (collection) => ({
      onSnapshot(onNext, onError) {
        const listener = { collection, onNext, onError };
        listeners.add(listener);
        deliver(listener);
        return () => listeners.delete(listener);
      },
    }),
    doc: (path) => ({
      get: () => read(path),
      acquire: (options) => acquire(path, options),
      set: (body) => write("set", path, body),
      update: (body) => write("update", path, body),
      delete: () => write("delete", path),
    }),
  };

  window.claude = {
    ...window.claude,
    use: async () => {
      while (await window.fakeDatabaseAvailability() === "silent") await wait();
      return await window.fakeDatabaseAvailability() === "open" ? database : null;
    },
  };
}
