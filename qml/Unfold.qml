// SPAppstore - how a page opens out of the round button that was tapped, and goes back into it (SettingsPage.qml, InfoDialog.qml).
// It draws nothing: "shown" goes from 0 (the button) to 1 (the page), and what is on the page takes its places from that.
import QtQuick 2.0

Item {
    id: unfold
    property Item page
    property real shown: 1
    property bool closing: false
    property var from: null                       // where the button is on the page
    property bool flies: from !== null && shown < 1

    function open(button) {
        run.stop(); closing = false
        from = null
        if (button) { var p = button.mapToItem(page, 0, 0); from = { "x": p.x, "y": p.y, "size": button.width } }
        shown = 0
        page.visible = true
        run.to = 1; run.duration = 340; run.easing.type = Easing.OutCubic; run.start()
    }
    function close() {
        if (!page.visible || closing) return
        closing = true
        run.stop(); run.to = 0; run.duration = 220; run.easing.type = Easing.InOutQuad
        if (shown === 0) shown = 0.01             // else nothing would change, and it would stay
        run.start()
    }
    function between(a, b) { return a + (b - a) * shown }
    function part(n) { return Math.max(0, Math.min(1, (shown - 0.45 - 0.07 * Math.min(n, 4)) / 0.27)) }       // what is on it comes one after the other
    onShownChanged: if (closing && shown === 0) { closing = false; page.visible = false; shown = 1 }
    NumberAnimation { id: run; target: unfold; property: "shown" }
}
