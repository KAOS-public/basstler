var planPageItemRecordsUrl = {{ item_records_url | tojson }};
var planPageShownItemRecords = {{ item_records.to_json() | tojson }};

function planPageShowPullRequest(card, record) {
  var chip = card.querySelector("[{{ vocabulary.live_state_attribute.PULL_REQUEST }}]");
  if (record["{{ vocabulary.item_record_field.PULL_REQUEST_API_URL }}"] === null) {
    if (chip) {
      chip.remove();
    }
    return;
  }
  if (!chip) {
    chip = document.createElement("a");
    chip.target = "_blank";
    chip.rel = "noopener";
    card.querySelector("[{{ vocabulary.live_state_attribute.STATUS_CHIP }}]").after(chip);
  }
  chip.className = "chip";
  chip.href = record["{{ vocabulary.item_record_field.PULL_REQUEST_URL }}"];
  chip.setAttribute("{{ vocabulary.live_state_attribute.PULL_REQUEST }}",
    record["{{ vocabulary.item_record_field.PULL_REQUEST_API_URL }}"]);
  chip.textContent = "#" + record["{{ vocabulary.item_record_field.PULL_REQUEST_NUMBER }}"];
}

function planPageApplyItemRecords(records) {
  Object.keys(records).forEach(function (anchor) {
    var record = records[anchor];
    var card = document.getElementById(anchor);
    var shown = planPageShownItemRecords[anchor];
    // An item the build did not know has no card: only a rebuild adds one.
    if (!card || !shown) {
      return;
    }
    if (record["{{ vocabulary.item_record_field.STATUS }}"] !== shown["{{ vocabulary.item_record_field.STATUS }}"]) {
      planPageShowStatus(card, record["{{ vocabulary.item_record_field.STATUS }}"]);
    }
    if (record["{{ vocabulary.item_record_field.PULL_REQUEST_API_URL }}"] !== shown["{{ vocabulary.item_record_field.PULL_REQUEST_API_URL }}"]) {
      planPageShowPullRequest(card, record);
    }
  });
  planPageShownItemRecords = records;
}

function planPageRereadItemRecords() {
  if (!planPageItemRecordsUrl) {
    return Promise.resolve();
  }
  return fetch(planPageItemRecordsUrl, { cache: "no-store" })
    .then(function (response) {
      // A page that cannot re-read its records keeps showing what it shows.
      return response.ok ? response.json() : null;
    })
    .then(function (records) {
      if (records) {
        planPageApplyItemRecords(records);
      }
    })
    .catch(function () {});
}
