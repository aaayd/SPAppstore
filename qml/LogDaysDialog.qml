// SPAppstore - after how many days the logs in the folder that all homebrew apps share are deleted.
import QtQuick 2.0

ChoiceDialog {
    id: keep
    objectName: "logDaysPage"
    property int days: store.st && store.st.logDays !== undefined ? store.st.logDays : 0

    function open() { show(0) }
    title: "Delete old logs"
    explains: "Logs of homebrew apps that are older than this are deleted now, and then every day. Copies on a USB stick stay."
    model: [1, 3, 7, 14, 30, 90, 0]
    delegate: ChoiceRow {
        u: keep.u
        width: keep.rowWidth; current: modelData === keep.days
        name: tr(modelData === 0 ? "Never" : "After " + store.count(modelData, "day"))
        onClicked: { keep.close(); if (!current) store.act("/api/logs/keep?days=" + modelData) }
    }
}
