(function () {
  var form = document.querySelector("[{{ local_build_attribute.STATE_PATH }}]");
  if (!form) {
    return;
  }
  var statePath = form.getAttribute("{{ local_build_attribute.STATE_PATH }}");
  var servedBuild = form.getAttribute("{{ local_build_attribute.SERVED_BUILD }}");
  var progress = document.querySelector("[{{ local_build_attribute.PROGRESS }}]");
  var pollMilliseconds = Number(form.getAttribute("{{ local_build_attribute.POLL_MILLISECONDS }}"));

  var alert = form.querySelector("[{{ local_build_attribute.REBUILD_FAILURE }}]");

  function showFailure(failure) {
    var note = form.querySelector("[{{ local_build_attribute.REBUILDING_NOTE }}]");
    var earlier = form.querySelector("[{{ local_build_attribute.EARLIER_FAILURE }}]");
    note.hidden = true;
    if (earlier) {
      earlier.hidden = true;
    }
    alert.textContent += failure;
    alert.hidden = false;
  }

  function readProgress() {
    fetch(progress.getAttribute("{{ local_build_attribute.PROGRESS }}"), { cache: "no-store" })
      .then(function (response) {
        return response.ok ? response.text() : progress.innerHTML;
      })
      .catch(function () {
        return progress.innerHTML;
      })
      .then(function (markup) {
        var wasOpen = progress.querySelector("details[open]") !== null;
        progress.innerHTML = markup;
        var details = progress.querySelector("details");
        if (details) {
          details.open = wasOpen;
        }
      });
  }

  function readState() {
    readProgress();
    fetch(statePath, { cache: "no-store" })
      .then(function (response) {
        return response.ok ? response.json() : null;
      })
      .catch(function () {
        return null;
      })
      .then(function (state) {
        if (state && (state["{{ build_state_field.SERVED_BUILD }}"] || "") !== servedBuild) {
          window.location.reload();
          return;
        }
        if (state && !state["{{ build_state_field.REBUILDING }}"]) {
          // Only a page with a place for it can say what failed without being loaded again.
          if (!alert) {
            window.location.reload();
            return;
          }
          readProgress();
          if (state["{{ build_state_field.FAILURE }}"]) {
            showFailure(state["{{ build_state_field.FAILURE }}"]);
          }
          return;
        }
        setTimeout(readState, pollMilliseconds);
      });
  }

  setTimeout(readState, pollMilliseconds);
})();
