// SPAppstore - which refresh runs, which one is to come, and whether one has to be tried again. Store.qml tells it what happens,
// and starts what "next" says.
//
//   "auto"   begun by the screen itself: leaves out what hardly changes, as the branches, if that was read today
//   "full"   the user tapped Refresh: reads everything
//   "none"
//
// There is only ever one of each. "full" does all that "auto" does, so it takes the place of an "auto" that waits, never the
// other way round; and a "full" waits for an "auto" that runs, instead of being lost.
//
// What it is doing follows from that (phase):
//
//   "running"   one is on its way
//   "wanted"    one is to come, as soon as the screen is seen and no other job runs
//   "waiting"   the last one had no connection, or did not get to its end: another "auto" after a while
//   "resting"   all is read
//
// Nothing tells the screen that the connection is back, so "waiting" needs a clock. It belongs to that phase and nobody starts
// or stops it: as long as something could not be reached, it is tried again.
import QtQuick 2.0

Item {
    property string running: "none"
    property string next: "auto"                  // opening the app reads the repositories
    property bool offline: false                  // something could not be reached the last time
    property bool missed: false                   // one was refused, or something else took its place
    property int tries: 0                         // begun by the screen since one last got through
    property bool active: true                    // the screen is seen, and no job runs: else the clock stands still
    property string phase: running !== "none" ? "running" : next !== "none" ? "wanted" : offline || missed ? "waiting" : "resting"

    // the car's connection takes up to five and a half minutes to be there; after that it is no longer looked for as often
    Timer { interval: tries < 18 ? 20000 : 60000; repeat: true; running: phase === "waiting" && active; onTriggered: { want("auto"); due() } }
    signal due()                                  // it is time to try again

    function want(kind) {
        if (kind === "full" ? running !== "full" : next === "none") next = kind
    }
    // something else is about to take the place of the one that runs: that has to be done again
    function interrupted() { if (next !== "full") next = running === "full" ? "full" : "auto" }
    function take() { var kind = next; next = "none"; if (kind === "auto") tries++; return kind }
    function started(kind) { running = kind }
    function refused() { missed = true }          // the service did not take it
    // no job runs. finished: the last one was a refresh; failed: something could not be reached
    function ended(finished, failed) {
        if (running !== "none") {
            missed = !finished
            if (finished && !failed) tries = 0
        }
        offline = failed
        running = "none"
    }
}
