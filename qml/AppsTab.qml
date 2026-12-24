// SPAppstore - the apps the repositories offer.
import QtQuick 2.0
import "Material.js" as M

SwipeList {
    id: tabList
    model: store.apps
    delegate: Rectangle {
        id: appRow
        // made for other IHU versions than this one: listed, but greyed out and not installable
        property bool unsupported: modelData.supported === false && modelData.state !== "self"
        x: tabList.rowX; width: tabList.width; height: 172 * u; radius: 24 * u; color: unsupported ? "#18191a" : M.card
        LetterIcon { u: store.u; x: 20 * u; y: 20 * u; picture: store.pictureOf(modelData); name: modelData.name; appId: modelData.id; dim: appRow.unsupported }
        Text { x: 106 * u; y: 12 * u; width: parent.width - 330 * u; elide: Text.ElideRight
               text: modelData.name; color: appRow.unsupported ? M.text3 : M.text; font.pixelSize: 30 * u }
        Text { x: 106 * u; y: 54 * u; width: parent.width - 330 * u; elide: Text.ElideRight
               text: modelData.version + (modelData.author !== "" ? "  |  " + modelData.author : "") + "  |  " + store.sizeText(modelData.size)
                     + (modelData.ihu ? "  |  IHU " + modelData.ihu : "")
               color: appRow.unsupported ? "#6b6e6d" : M.text2; font.pixelSize: 22 * u }
        Text { x: 106 * u; y: 88 * u; width: parent.width - 330 * u; height: 70 * u; wrapMode: Text.WordWrap
               maximumLineCount: 2; elide: Text.ElideRight
               text: appRow.unsupported ? (store.st && store.st.ihu ? "Your IHU is not supported for this application"
                                                                  : "Your IHU's version could not be read, so this cannot be installed")
                     : modelData.state === "foreign" ? "Already on the unit, not installed by the Store. The Store leaves it alone."
                     : modelData.state === "self" ? "This is the Store itself."
                     : modelData.summary
               color: appRow.unsupported ? M.text3 : M.text2; font.pixelSize: 22 * u }
        StoreButton {
            property bool canInstall: !appRow.unsupported && (modelData.state === "available" || modelData.state === "update")
            u: store.u
            anchors.right: parent.right; anchors.rightMargin: 18 * u; anchors.verticalCenter: parent.verticalCenter
            width: 190 * u; height: 72 * u; textSize: 24
            kind: modelData.state === "update" ? "good" : "filled"
            label: modelData.state === "installed" ? "Installed" : appRow.unsupported ? "Not supported"
                   : modelData.state === "available" ? "Install" : modelData.state === "update" ? "Update" : "Not available"
            active: canInstall && !store.busy
            onClicked: store.ask((modelData.state === "update" ? "Update " : "Install ") + modelData.name + " " + modelData.version + "?",
                                 "From: " + store.repoText(store.repos[modelData.repo]) + (modelData.madeFor === false ? "\n\nThis app is not made for your IHU" + (store.st.ihu ? " " + store.st.ihu.replace(", ", " or ") : "") + ". It may not work, or cause trouble." : "")
                                 + "\n\nApps run with full access to the head unit. Install only from sources you trust.",
                                 "/api/install?repo=" + modelData.repo + "&id=" + modelData.id,
                                 (modelData.state === "update" ? "Updating " : "Installing ") + modelData.name)
        }
    }
    Text {
        visible: store.online && store.apps.length === 0 && store.jobText() === ""
        x: tabList.rowX; width: tabList.width; wrapMode: Text.WordWrap; color: M.text2; font.pixelSize: 26 * u
        text: store.repos.length === 0 ? "No repositories yet. Add one on the Repositories tab: type its GitHub name (user/repo) or its web address."
              : store.allOff() ? "Every repository is switched off. Switch one on, on the Repositories tab."
                                      : "No apps listed. Refresh on the Repositories tab; the unit needs an internet connection."
    }
}
