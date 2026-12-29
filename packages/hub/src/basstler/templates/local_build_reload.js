(function () {
  var form = document.querySelector("[{{ local_build_attribute.STATE_PATH }}]");
  if (!form) {
    return;
  }
  var statePath = form.getAttribute("{{ local_build_attribute.STATE_PATH }}");
  var servedBuild = form.getAttribute("{{ local_build_attribute.SERVED_BUILD }}");
  var pollMilliseconds = Number(form.getAttribute("{{ local_build_attribute.POLL_MILLISECONDS }}"));

  function showFailure(failure) {
    var note = form.querySelector("[{{ local_build_attribute.REBUILDING_NOTE }}]");
    var alert = form.querySelector("[{{ local_build_attribute.REBUILD_FAILURE }}]");
    var earlier = form.querySelector("[{{ local_build_attribute.EARLIER_FAILURE }}]");
    note.hidden = true;
    if (earlier) {
      earlier.hidden = true;
    }
    alert.textContent += failure;
    alert.hidden = false;
  }

  function readState() {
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
