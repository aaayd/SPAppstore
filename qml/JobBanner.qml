// SPAppstore - what is being done right now, above the lists, while the rest can be used: the refresh of the repositories,
// or apps that are updated one after the other, and then how that went. It slides in and out, and keeps its last words
// while it goes. In the place on the home screen it is one line.
import QtQuick 2.0

Item {
    id: banner
    objectName: "jobBanner"
    property var store                            // Store.qml: the state, and what can be asked of it
    property real u: store.u
    property bool small: store.widget
    property bool going: store.jobText() !== ""
    property bool on: going || !!store.outcome
    property bool over: said.failed !== undefined // it says how it went
    property real full: Math.max((small ? 60 : 92) * u, over ? words.height + (small ? 20 : 36) * u : 0)
    property var now: going ? store.jobSays() : store.outcome
    property var said: ({ "title": "", "detail": "", "count": "", "part": -1 })

    function keep() { if (on && now) said = now }
    onNowChanged: keep()
    onOnChanged: keep()
    Component.onCompleted: keep()

    height: on ? full : 0
    visible: height > 0
    opacity: full > 0 ? height / full : 0
    Behavior on height { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }

    Rectangle {
        anchors.fill: parent; radius: 20 * u; color: paint.card; clip: true
        Rectangle {
            id: disc
            x: (banner.small ? 12 : 20) * u; anchors.verticalCenter: parent.verticalCenter; anchors.verticalCenterOffset: banner.over ? 0 : -3 * u
            width: (banner.small ? 40 : 56) * u; height: width; radius: width / 2; color: !banner.over ? paint.tonal : banner.said.failed ? paint.danger : paint.good
            Image {
                visible: !banner.over
                anchors.centerIn: parent; width: parent.width * 0.62; height: width; smooth: true; source: "icon-refresh.png"
                NumberAnimation on rotation { from: 0; to: 360; duration: 1200; loops: Animation.Infinite; running: banner.going && banner.visible }
            }
            Image { visible: banner.over && !banner.said.failed; anchors.centerIn: parent; width: parent.width * 0.62; height: width; smooth: true; source: "icon-check.png" }
            Text { visible: banner.over && banner.said.failed === true; anchors.centerIn: parent; text: "!"; color: paint.overDanger; font.pixelSize: parent.width * 0.62; font.bold: true }
        }
        Column {
            id: words
            anchors.left: disc.right; anchors.leftMargin: 18 * u; anchors.right: count.left; anchors.rightMargin: 16 * u
            anchors.verticalCenter: disc.verticalCenter; spacing: 2 * u
            Text { visible: !banner.small; width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                   text: tr(banner.said.title); color: paint.text; font.pixelSize: 26 * u }
            Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                   wrapMode: banner.over ? Text.Wrap : Text.NoWrap; maximumLineCount: banner.over ? (banner.small ? 2 : 6) : 1
                   text: !banner.small ? tr(banner.said.detail) : banner.over ? tr(banner.said.title) + ". " + tr(banner.said.detail) : tr(banner.said.line ? banner.said.line : banner.said.detail); color: banner.small ? paint.text : paint.text2; font.pixelSize: 22 * u }
        }
        StoreButton {                             // not the apps that still wait; or, when it is over, enough of that
            id: cross
            property bool rest: !banner.over && banner.said.waiting > 0
            property bool stop: !banner.over && !rest && store.mayCancel(store.running())      // the only one, still being downloaded
            u: banner.u
            visible: banner.over || rest || stop
            anchors.right: parent.right; anchors.rightMargin: 8 * u; anchors.verticalCenter: disc.verticalCenter
            width: (banner.small ? 56 : 72) * u; height: width; kind: "icon"
            label: rest ? "Leave the rest" : stop ? "Cancel" : "Close"; icon: "icon-clear.png"
            active: banner.on
            onClicked: if (rest) store.act("/api/queue/stop"); else if (stop) store.cancel(store.running()); else store.outcome = null
        }
        Text { id: count; anchors.right: cross.visible ? cross.left : parent.right; anchors.rightMargin: (cross.visible ? 4 : 24) * u; anchors.verticalCenter: disc.verticalCenter
               text: tr(banner.said.count); color: paint.text2; font.pixelSize: 22 * u }

        Rectangle {                               // the bar: it fills when the size is known, and runs when not
            id: track
            visible: !banner.over
            x: 24 * u; width: parent.width - 48 * u; height: 4 * u; radius: 2 * u; color: paint.line; clip: true
            anchors.bottom: parent.bottom; anchors.bottomMargin: (banner.small ? 3 : 6) * u
            Rectangle {
                visible: banner.said.part >= 0
                width: parent.width * Math.max(0, banner.said.part); height: parent.height; radius: 2 * u; color: paint.primary
                Behavior on width { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }
            }
            Rectangle {
                id: runner
                visible: banner.said.part < 0
                width: parent.width * 0.3; height: parent.height; radius: 2 * u; color: paint.primary
                SequentialAnimation on x {
                    running: banner.going && banner.visible && banner.said.part < 0; loops: Animation.Infinite
                    NumberAnimation { from: -runner.width; to: track.width; duration: 1200; easing.type: Easing.InOutQuad }
                }
            }
        }
    }
}
