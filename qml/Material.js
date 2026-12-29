// SPAppstore - the colours of the whole app: Material Design 3, dark, by the role they play. Change them here only.
.pragma library

var surface = "#131314"            // behind everything
var card = "#1e1f20"               // cards and bars
var cardOff = "#18191a"            // the card of an app that is not for this unit
var dialog = "#282a2c"
var raised = "#37393b"             // keys, the off state of a switch
var line = "#444746"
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
