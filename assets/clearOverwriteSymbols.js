
// if overwriting controls are visible, hide if a click is not on the overwriting controls or the 'save' button
$(document).click(function() {

  var container = $("#save-status-symbols-inner");
  var button = $("#button-save-dashboard");

  if (!container.is(event.target) && !container.has(event.target).length &&
      !button.is(event.target) && !button.has(event.target).length &&
      $(container).is(':visible')) {
    container.hide();
  }

  if (button.is(event.target) || button.has(event.target).length && !$(container).is(':visible')) {
    container.show();
  }
});
