// The page's database as the test's own process keeps it: every read and write is a call
// of a function the test exposes, so the documents outlive a reload of the page.
{
  const listeners = [];

  const deliver = async ({ collection, onNext }) => {
    const documents = await window.readFakeCollection(collection);
    const docs = Object.entries(documents).map(([id, body]) => ({ id, exists: true, data: () => body }));
    onNext({ docs, size: docs.length, empty: !docs.length, metadata: { fromCache: false, hasPendingWrites: false } });
  };

  const write = async (kind, path, body) => {
    const refusal = await window.writeFakeDocument(kind, path, body ?? null);
    if (refusal) throw { code: refusal, message: refusal };
    await Promise.all(listeners.map(deliver));
  };

  window.deliverFakeDatabase = () => Promise.all(listeners.map(deliver));

  const database = {
    collection: (collection) => ({
      onSnapshot(onNext) {
        listeners.push({ collection, onNext });
        deliver({ collection, onNext });
        return () => {};
      },
    }),
    doc: (path) => ({
      set: (body) => write("set", path, body),
      update: (body) => write("update", path, body),
      delete: () => write("delete", path),
    }),
  };

  window.claude = {
    ...window.claude,
    use: async () => {
      const availability = await window.fakeDatabaseAvailability();
      if (availability === "silent") return new Promise(() => {});
      return availability === "open" ? database : null;
    },
  };
}
