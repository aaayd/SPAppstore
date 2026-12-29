// SPAppstore - the list on a tab: it scrolls up and down, and a clear swipe to the side changes the tab.
//
// The list follows the finger both ways, so nothing has to take the touch away from it: MouseArea.drag, which
// would do that, does not exist in the unit's Qt (its MouseArea was built without it). The sideways part only
// shows, as "slip", once the movement is clearly sideways; a scroll at a slant stays a scroll. The rows of
// the list have to use x: list.rowX.
//
// The list reaches up to the tabs at their highest place. "lead" is the room at its top for what lies over it there
// (Store.qml: fold); "intro" comes after that, and scrolls away with the rows.
import QtQuick 2.0

ListView {
    id: list
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property bool sideways: false                 // what this movement is: the first of the two that is clear, to its end
    property bool scrolling: false
    property real slip: sideways ? -contentX : 0  // how far the page has moved with the finger
    property real rowX: contentX                  // keeps the rows in place; the page is moved by slip instead
    property real fromY: 0
    property var keyOf: null                      // tells one row from the others, for a list whose rows change places
    property var had: null                        // the rows before
    property real lead: 0
    property real tail: 0                         // the same at its end, for the bar along the bottom
    property Component intro: null
    property bool placing: false                  // it is moved by this file, not by a finger
    property bool atTop: true
    property real lastY: 0                        // contentY as it was
    property var rows                             // the model, for a list that stays where it is when that changes

    // A new model puts a list back to its top. Apps come and go while others are being installed: that must not move what one reads
    onRowsChanged: {
        if (!rows) return                         // the unit's Qt also calls this when the list is made: a list with "model" would lose that
        if (!made) return                         // and so early that nothing below has its value yet: once it is made
        if (!visible && had) { waits = true; return }      // nobody sees it: when it is opened
        take()
    }
    Component.onCompleted: if (rows && !had) { if (visible) take(); else waits = true }
    // To make a card is what costs most here, on the unit so much that the screen stands still. With the same rows in the same places
    // the cards stay, and get what is new in them: a delegate reads its row with now(index, modelData), once, into a property.
    property bool waits: false
    property var fresh: null                      // the newer data for the cards that are there, and which set of cards that is for
    property var made: ({ "n": 0 })               // that set's number; not a property of its own, as the cards about to go must not follow it
    function now(index, data) { return fresh !== null && fresh.of === made.n && fresh.rows[index] ? fresh.rows[index] : data }
    function same() {
        if (!keyOf || !had || count === 0 || had.length !== rows.length || count !== rows.length) return false
        for (var i = 0; i < rows.length; i++) if (keyOf(rows[i]) !== keyOf(had[i])) return false
        return true
    }
    function take() {
        waits = false
        if (same()) { had = rows; fresh = { "of": made.n, "rows": rows }; follow(); return }
        made.n++
        placing = true
        var y = contentY, edge = y + covered()    // where the rows begin that can be seen
        var at = count > 0 ? indexAt(width / 2, edge + 1) : -1
        if (at < 0 && count > 0) at = indexAt(width / 2, edge + spacing + 1)
        var item = at >= 0 && !atTop ? itemAt(width / 2, edge + 1) || itemAt(width / 2, edge + spacing + 1) : null
        var past = item ? y - item.y : 0, scrolled = !!item, was = had, wasTop = atTop
        had = rows
        // The row at the top may have its place elsewhere now. One that has moved itself is not followed, but the next that has not
        for (var tries = 0; item && keyOf && was && at + tries < was.length && tries < 8; tries++) {
            var key = keyOf(was[at + tries]), to = -1
            for (var i = 0; i < rows.length && to < 0; i++) if (keyOf(rows[i]) === key) to = i
            if (to >= 0) { at = to; past = y - item.y; break }
            item = itemAt(width / 2, item.y + item.height + spacing + 1)
        }
        model = rows
        if (count === 0 || wasTop) toTop()
        else if (!scrolled) contentY = Math.max(originY, Math.min(y, lowest()))      // among what is above the rows
        else {
            at = Math.min(at, count - 1)
            positionViewAtIndex(at, ListView.Beginning)
            var row = rowAt(at)
            contentY = Math.max(originY, Math.min((row ? row.y : contentY) + past, lowest()))
        }
        placed()
    }
    function rowAt(index) {                       // one that is in sight; near the end it is not the first of them
        for (var y = contentY + 1; y < contentY + height; y += 20 * u) if (indexAt(width / 2, y) === index) return itemAt(width / 2, y)
        return null
    }
    function lowest() { return Math.max(originY, originY + contentHeight - height) }
    function within(y) { return Math.max(originY, Math.min(y, lowest())) }
    function far() { return within(contentY) - originY }       // how far it was scrolled; not past an end
    function covered() { return Math.max(0, lead - store.folded) }
    function follow() { if (!moving && contentY > lowest()) contentY = lowest() }       // it gets shorter: its end stays at the end
    function toTop() { contentY = originY; placed() }
    function placed() { placing = false; lastY = contentY; atTop = far() < 1; if (visible) store.scrolled(0, far()) }
    onLeadChanged: if (atTop) keepTop.start()     // the list has to know of it first
    Timer { id: keepTop; interval: 1; onTriggered: if (!list.moving) list.toTop() }
    onOriginYChanged: if (atTop && !moving && !placing) keepTop.start()

    header: Item {
        width: list.width; height: list.lead + inside.height
        Loader { id: inside; x: list.rowX; y: list.lead; width: list.width; sourceComponent: list.intro }
    }
    footer: Item { width: 1; height: list.tail + list.extra }
    // A list a little longer than its place could not be scrolled until the bars are out of the way: it gets that much longer
    property real extra: 0
    function lengthen() {
        var need = Math.max(lead, tail), over = contentHeight - extra - height
        var more = count > 0 && over > 1 && over < need ? need - over : 0
        if (Math.abs(more - extra) > 0.5) extra = more
    }
    onContentHeightChanged: longer.restart()
    onHeightChanged: longer.restart()
    Timer { id: longer; interval: 1; onTriggered: list.lengthen() }

    // Let go halfway between open and folded: on to the nearer of them. What still is to be scrolled takes the page along.
    function settleBars() {
        var to = store.barsTo(far())
        if (to >= 0) { glide.to = originY + to; glide.start() }
    }
    NumberAnimation { id: glide; target: list; property: "contentY"; duration: 160; easing.type: Easing.OutCubic }

    clip: true; spacing: Math.round(12 * u)         // whole pixels: the pictures in the rows stay sharp
    // a scroll that glides on must not drift to the side unseen: the next touch would be taken for a swipe
    flickableDirection: scrolling ? Flickable.VerticalFlick : Flickable.HorizontalAndVerticalFlick
    onScrollingChanged: if (scrolling) contentX = 0

    // Past an end a list only goes half as far as the finger. Sideways it is always past the end.
    function movedY() {
        if (pulled > 0) return 2 * pulled
        var top = originY, bottom = Math.max(top, originY + contentHeight - height)
        var over = contentY < top ? top - contentY : contentY > bottom ? contentY - bottom : 0
        return Math.abs(contentY - fromY) + over
    }
    // half the finger's way to the side; the unit's Qt 5.1 moves a list by a third only when it is pulled to the right
    function movedX() { return contentX < 0 ? -contentX * 1.45 : contentX }
    function clearly(far) { return movedX() * 2 > far * u && movedX() > movedY() }

    onDragStarted: { back.stop(); glide.stop(); fromY = contentY; pulled = 0; sideways = false; scrolling = false }
    // All of it is in sight: it stays where it is, and does not go behind the tabs and back. How far it was pulled still tells
    // a scroll from a swipe
    property real pulled: 0
    function stay() {
        if (placing || contentHeight > height + 1 || contentY === originY) return
        if (dragging) pulled = Math.max(pulled, Math.abs(contentY - originY))
        placing = true
        contentY = originY
        placing = false
        lastY = contentY; atTop = true
    }
    onContentYChanged: {
        stay()
        if (dragging && !sideways && !scrolling && movedY() > 14 * u && movedY() > movedX()) scrolling = true
        if (placing) return
        // from contentY alone: where the list begins (originY) is a guess of Qt's, which it corrects while rows come and go
        var by = within(contentY) - within(lastY)
        lastY = contentY; atTop = far() < 1
        if (visible && by !== 0) store.scrolled(by, far())
    }
    onContentXChanged: if (dragging && !sideways && !scrolling && clearly(24)) sideways = true
    onDragEnded: {
        if (!sideways) return
        var step = contentX > 0 ? 1 : -1
        if (clearly(100)) store.turn(step)
        settle.start()                            // the list still wants to run on sideways: stopped right after this
    }
    onMovementEnded: if (!dragging) { scrolling = false; if (!sideways) settleBars(); if (!settle.running && !back.running && contentX !== 0) back.start() }
    onVisibleChanged: if (visible) { if (waits) take() } else { back.stop(); glide.stop(); settle.stop(); cancelFlick(); sideways = false; scrolling = false; contentX = 0 }
    Timer { id: settle; interval: 1; onTriggered: { list.cancelFlick(); back.start() } }
    NumberAnimation { id: back; target: list; property: "contentX"; to: 0; duration: 160; easing.type: Easing.OutCubic }
}
