// SPAppstore - the pictures of an app's page, each as large as the screen. A swipe shows the next one, a tap closes it.
import QtQuick 2.0

Rectangle {
    id: view
    objectName: "picturePage"
    property real u: 1
    property string api: ""
    property var pictures: []
    property int at: list.count > 0 && width > 0 ? Math.max(0, Math.min(list.count - 1, Math.round(list.contentX / width))) : 0

    visible: false
    color: "#000000"
    function open(all, url) {
        var there = [], from = 0
        for (var i = 0; i < all.length; i++) {
            if (all[i].state !== "ready") continue
            if (all[i].url === url) from = there.length
            there.push(all[i])
        }
        pictures = there; visible = true
        fade.stop(); fade.to = 1; fade.start()
        list.positionViewAtIndex(from, ListView.Beginning)
    }
    function close() { fade.stop(); fade.to = 0; if (shown === 0) shown = 0.01; fade.start() }      // else nothing would change, and it would stay, unseen and over everything
    property real shown: 0
    NumberAnimation { id: fade; target: view; property: "shown"; duration: 170; easing.type: Easing.OutQuad }
    onShownChanged: if (shown === 0 && fade.to === 0) { visible = false; pictures = [] }
    opacity: shown

    MouseArea { anchors.fill: parent }
    ListView {
        id: list
        anchors.fill: parent; scale: 0.93 + 0.07 * view.shown
        orientation: ListView.Horizontal; snapMode: ListView.SnapOneItem; boundsBehavior: Flickable.StopAtBounds; cacheBuffer: 0
        model: view.pictures
        delegate: Item {
            id: one
            property real part: Math.min(3 * view.u, view.width / modelData.w, view.height / modelData.h)
            width: view.width; height: view.height
            Image {
                anchors.centerIn: parent; width: Math.round(modelData.w * one.part); height: Math.round(modelData.h * one.part)
                smooth: true; asynchronous: true; cache: false; sourceSize.width: width; sourceSize.height: height
                source: view.visible ? view.api + modelData.url : ""
            }
            MouseArea { anchors.fill: parent; onClicked: view.close() }
        }
    }
    Rectangle {
        x: 12 * u; y: 12 * u; width: 72 * u; height: width; radius: width / 2; color: paint.scrim
        StoreButton { u: view.u; anchors.fill: parent; kind: "icon"; icon: "icon-back.png"; label: "Close the picture"; onClicked: view.close() }
    }
    Rectangle {
        visible: view.pictures.length > 1
        anchors.bottom: parent.bottom; anchors.bottomMargin: 20 * u; anchors.horizontalCenter: parent.horizontalCenter
        width: place.width + 36 * u; height: 44 * u; radius: height / 2; color: paint.scrim
        Text { id: place; anchors.centerIn: parent; text: tr((view.at + 1) + " of " + view.pictures.length); color: paint.text; font.pixelSize: 22 * u }
    }
}
