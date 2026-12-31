.pragma library

// Enter and Space do what a click does. Runs `click` for them and takes the key; a held key runs it once.
function press(event, click) {
    if (event.key !== Qt.Key_Return && event.key !== Qt.Key_Enter && event.key !== Qt.Key_Space)
        return;
    event.accepted = true;
    if (!event.isAutoRepeat)
        click();
}
