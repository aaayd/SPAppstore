// SPAppstore - the model behind the screen: the last state the Store service gave, and the way to ask it (core/api.c).
// It knows nothing of what is shown. Store.qml acts on each answer (onAnswered), the other files show "st".
import QtQuick 2.0

Item {
    property string api: "http://127.0.0.1:47110"
    property var st: null                         // last state from the service
    property bool online: false
    property int misses: 0
    property int every: 1500                      // ms from one poll to the next
    // the service has answered. first: after it was not there, or for the first time; same: with nothing new
    signal answered(bool first, bool same)

    property bool waiting: false                  // it has not answered the last poll yet: the timer waits for that, but not for ever
    property double askedAt: 0

    function request(method, path, done) {
        var xhr = new XMLHttpRequest()
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== 4) return
            var obj = null
            if (xhr.status === 200 || xhr.status === 404) {
                try { obj = JSON.parse(xhr.responseText) } catch (e) { obj = null }
            }
            done(obj)
        }
        xhr.open(method, api + path)
        xhr.send()
    }

    // The service says "same" if nothing has changed since the state that "tag" belongs to. Then "st" stays as it is: setting it
    // has everything on the screen worked out again, which is felt while a list is scrolled. An older service has no tag.
    function poll(done) {
        waiting = true; askedAt = Date.now()
        request("GET", "/api/state" + (st && st.tag ? "?have=" + st.tag : ""), function (s) {
            waiting = false
            if (!s) { misses++; if (misses > 3) online = false; if (done) done(); return }
            misses = 0
            var first = !online, same = s.same === true
            if (!same) st = s                     // before online: the items on the screen look at both
            online = true
            if (done) done()
            answered(first, same)
        })
    }

    Timer {
        interval: every; running: true; repeat: true; triggeredOnStart: true
        onTriggered: if (!waiting || Date.now() - askedAt > 10000) poll()
    }
}
