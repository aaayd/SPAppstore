// SPAppstore - the whole screen of the unit, see-through, with the app inside the area it was given.
//
// The window always covers all 768 x 1024 pixels and never moves (view/shell.cpp). The unit says
// where on it the app may draw: 748 x 576 on the home screen, 748 x 856 in full screen. On the home
// screen the unit's own banner lies over the top 179 pixels of that and takes the touches there; it
// tells where the free part starts (touchY), so the app begins below it, 748 x 397.
// The view process sets the safe... and touchY properties from that; until then the app fills the window.
import QtQuick 2.0

Item {
    id: plane
    width: 768; height: 1024

    property int safeX: 0
    property int safeY: 0
    property int safeWidth: 0
    property int safeHeight: 0
    property int touchY: 0
    property int banner: (layoutState === 3 && touchY > safeY && touchY < safeY + safeHeight - 100) ? touchY - safeY : 0
    property int layoutState: 0                   // 3: a place on the home screen, 4: full screen, 0: not told
    signal fullScreenAsked()                      // the view process passes it on to the unit
    property int light: 0                         // the colour of the car's mood light, 2 to 8, or 0; told again when it changes (view/mood.cpp)
    property int plain: 0                         // 1: the user does not want it; told before the service can say so

    Paint { id: paint; mood: (app.st && app.st.mood !== undefined ? !app.st.mood : plane.plain) ? 0 : plane.light }

    Banner {                                      // nothing to press: the unit takes the touches there
        store: app
        visible: plane.banner > 0
        x: plane.safeX; y: plane.safeY; width: plane.safeWidth; height: plane.banner
    }
    Store {
        id: app
        x: plane.safeX; y: plane.safeY + plane.banner
        width: plane.safeWidth > 0 ? plane.safeWidth : plane.width
        height: plane.safeHeight > 0 ? plane.safeHeight - plane.banner : plane.height
        canFullScreen: plane.layoutState === 3
        onScreen: plane.layoutState === 0 || plane.layoutState === 3 || plane.layoutState === 4
        onFullScreenAsked: plane.fullScreenAsked()
    }
}
