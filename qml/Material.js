// SPAppstore - the colours of the whole app: Material Design 3, dark, by the role they play. Change them here only.
.pragma library

var surface = "#131314"            // behind everything
var card = "#1e1f20"               // cards and bars
var cardOff = "#18191a"            // the card of an app that is not for this unit
var dialog = "#282a2c"
var raised = "#37393b"             // keys, the off state of a switch
var line = "#444746"
var off = "#2b2c2e"                // a button that is not active
var text = "#e3e3e3"
var text2 = "#c4c7c5"              // less important text
var text3 = "#8e918f"
var scrim = "#b3000000"            // over the page, behind a dialog

var primary = "#a8c7fa"
var onPrimary = "#062e6f"
var tonal = "#364050"
var onTonal = "#d7e3f8"
var good = "#6dd58c"
var onGood = "#0a3818"
var goodCard = "#0f5223"           // the same, quieter: a version that can be updated to
var onGoodCard = "#c4eed0"
var danger = "#f2b8b5"
var onDanger = "#601410"
var red = "#c62828"                // the button that removes something
var onRed = "#ffffff"

var errorCard = "#4a1512"
var onErrorCard = "#f9dedc"
var warn = "#ffca45"                // the warning sign
var warnCard = "#453600"
var onWarnCard = "#ffdf99"
var infoCard = "#0f3057"
var onInfoCard = "#d3e3fd"

// letter icons: [background, letter]
var tones = [["#004a77", "#c2e7ff"], ["#0f5223", "#c4eed0"], ["#5c3f00", "#ffdf99"], ["#5b2a62", "#fbd7ff"], ["#00504c", "#a5f2ec"], ["#6b2b1f", "#ffdad2"]]
function tone(id) { return tones[(parseInt(id, 16) || 0) % tones.length] }

// The mood light of the car, 2 to 8 as the unit counts its colours, or 0: then all stays as above. The program tells it before it
// opens the screen (view/mood.cpp), and this file is read before the first item is made, so nothing ever changes its colour in sight.
// Each colour is about as light here as it is above, only of another hue, so what can be read above can be read here. Green, red and
// yellow mean something and stay.
var mood = /^mood [2-8]$/.test(Qt.application.version) ? parseInt(Qt.application.version.charAt(5), 10) : 0
var moods = {      // surface, card, cardOff, dialog, raised, line, off, text, text2, text3;
                   // primary, onPrimary, tonal, onTonal, infoCard, onInfoCard
    "2": ["#121316", "#1e1f23", "#18191c", "#28292f", "#37383f", "#45464d", "#2b2c31", "#e3e3e5", "#c5c6c9", "#8f9095",
          "#dadded", "#232536", "#3d404f", "#e2e4ee", "#313446", "#e2e4ef"],      // Frosty White
    "3": ["#17120d", "#241e16", "#1d1812", "#30281e", "#41372a", "#4f4437", "#322b21", "#e6e3df", "#cbc5bf", "#978f86",
          "#f5c893", "#382100", "#543c1d", "#f2e2cf", "#4b2f04", "#f3e1cd"],      // Toscana White
    "4": ["#17130b", "#241e13", "#1d180f", "#30291a", "#413724", "#4f4531", "#322b1d", "#e6e3dd", "#cbc6bc", "#978f81",
          "#f5d24f", "#332300", "#543d03", "#f1e3c7", "#463200", "#f3e3c3"],      // Ember Gold
    "5": ["#19110d", "#281c16", "#201612", "#36251e", "#48332a", "#564137", "#372821", "#e8e2df", "#cfc4bf", "#9d8c85",
          "#ff8e65", "#441500", "#61331d", "#fdddcf", "#592205", "#ffdcce"],      // Sunset
    "6": ["#0f150f", "#192218", "#141b14", "#212e21", "#2e3e2e", "#3b4b3b", "#243024", "#e0e5e0", "#c1c9c1", "#899488",
          "#7de37c", "#003102", "#264b26", "#d5ecd4", "#114113", "#d3edd2"],      // Rainforest
    "7": ["#0e141a", "#181f29", "#141921", "#212a38", "#2d3a4a", "#3a4759", "#242d39", "#e0e3e9", "#c0c7cf", "#88919e",
          "#7bb3ff", "#012551", "#254268", "#d5e6fe", "#113562", "#d4e6ff"],      // Glacier Blue
    "8": ["#171117", "#241b25", "#1d161e", "#312532", "#413343", "#4f4051", "#322834", "#e6e1e6", "#cbc3cc", "#978c98",
          "#e898f2", "#3a133f", "#543358", "#f2dcf5", "#4a2350", "#f4dbf7"]       // Grape Yard
}
if (mood) {
    var m = moods[mood]
    surface = m[0]; card = m[1]; cardOff = m[2]; dialog = m[3]; raised = m[4]
    line = m[5]; off = m[6]; text = m[7]; text2 = m[8]; text3 = m[9]
    primary = m[10]; onPrimary = m[11]; tonal = m[12]; onTonal = m[13]; infoCard = m[14]
    onInfoCard = m[15]
}

// the icons that are pale blue, or of the accent's colour, have another picture then (tools/make-icons.py)
var pale = ["apps", "check", "info", "install", "more", "repos", "settings", "tick", "versions", "view-list", "view-names", "view-pictures"]
function icon(file) {
    if (!mood || file.substr(0, 5) !== "icon-") return file
    var name = file.slice(5, -4)
    return name === "ring" || name === "turning" ? "icon-" + name + "-" + mood + ".png" : pale.indexOf(name) >= 0 ? "icon-" + name + "-mood.png" : file
}
