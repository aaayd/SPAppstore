// SPAppstore - uninstalls an app. While that app is open the unit does not remove it: the button is grey then, with the bars of what
// plays, and a tap says why. It comes back by itself (core/store/inuse.c).
import QtQuick 2.0

StoreButton {
    id: remove
    property var store
    property bool ready: true                      // the place for it is there: it does not come out just now
    property bool inUse: false

    kind: "red"; label: "Uninstall"; icon: "icon-remove.png"
    held: inUse
    active: ready && store.canRemove && store.removing === ""
    PlayingBars { objectName: "playing"; u: remove.u; visible: remove.inUse; anchors.right: parent.right; anchors.rightMargin: -4 * u; y: -4 * u }
}
