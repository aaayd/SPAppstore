// SPAppstore - the tables of Paint.qml: the colours for each mood light of the car, and what goes with them.
.pragma library

// letter icons: [background, letter]
var tones = [["#004a77", "#c2e7ff"], ["#0f5223", "#c4eed0"], ["#5c3f00", "#ffdf99"], ["#5b2a62", "#fbd7ff"], ["#00504c", "#a5f2ec"], ["#6b2b1f", "#ffdad2"]]

// Each colour is about as light here as the usual one is, only of another hue, so what can be read there can be read here.
var names = ["surface", "card", "cardOff", "dialog", "raised", "line", "off", "text", "text2", "text3", "primary", "overPrimary", "tonal", "overTonal", "infoCard", "overInfoCard"]
var moods = {                   // in the order of the names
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

// the icons that have another picture with a mood light
var pale = ["apps", "check", "info", "install", "language", "more", "repos", "settings", "tick", "versions", "view-list", "view-names", "view-pictures"]
