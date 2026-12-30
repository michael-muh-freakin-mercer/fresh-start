import QtQuick

// Warps `sheet` (a rectangle of `source`) down a funnel into the target point,
// like a window being sucked into a dock icon. progress 0 is the sheet at rest,
// 1 is fully swallowed.
//
// Qt needs a compiled shader to bend an image, so this cuts it into thin
// horizontal bands instead and places each one along the funnel's curve.
Item {
  id: root

  property Item source: null
  property rect sheet: Qt.rect(0, 0, 0, 0)
  property real targetX: 0
  property real targetY: 0
  property real progress: 0

  readonly property int bandHeight: 4
  readonly property real mouth: 12

  readonly property bool targetAbove: targetY < sheet.y + sheet.height / 2
  readonly property real nearRest: targetAbove ? sheet.y : sheet.y + sheet.height
  readonly property real farRest: targetAbove ? sheet.y + sheet.height : sheet.y

  // The sides bend first, then the near edge is pulled in, then the far edge
  // follows, which is what makes it look stretched by suction.
  readonly property real bend: ramp(progress, 0, 0.45)
  readonly property real nearNow: mix(nearRest, targetY, ramp(progress, 0.10, 0.70))
  readonly property real farNow: mix(farRest, targetY, ramp(progress, 0.35, 1))
  readonly property real sheetTop: Math.min(nearNow, farNow)
  readonly property real sheetBottom: Math.max(nearNow, farNow)

  readonly property real bandsTop: Math.floor(Math.min(sheet.y, targetY))
  readonly property real bandsBottom: Math.ceil(Math.max(sheet.y + sheet.height, targetY))

  function mix(a, b, t) { return a + (b - a) * t }

  function ramp(value, from, to) {
    var t = Math.max(0, Math.min(1, (value - from) / (to - from)))
    return t * t * (3 - 2 * t)
  }

  // How far the funnel has closed at height y: 0 at the far edge, 1 at the icon.
  function pinch(y) {
    return bend * ramp((farRest - y) / ((farRest - targetY) || 1), 0, 1)
  }

  ShaderEffectSource {
    id: snapshot
    sourceItem: root.source
    sourceRect: root.sheet
    mipmap: true
    visible: false
  }

  Repeater {
    model: Math.ceil((root.bandsBottom - root.bandsTop) / root.bandHeight)

    Item {
      id: band
      required property int index

      readonly property real middle: y + root.bandHeight / 2
      readonly property real closed: root.pinch(middle)
      readonly property real center: centerAt(closed)

      function centerAt(amount) {
        return root.mix(root.sheet.x + root.sheet.width / 2, root.targetX, amount)
      }

      y: root.bandsTop + index * root.bandHeight
      width: root.width
      height: root.bandHeight
      clip: true
      visible: y < root.sheetBottom && y + height > root.sheetTop

      ShaderEffect {
        property var source: snapshot

        width: root.mix(root.sheet.width, root.mouth, band.closed)
        height: Math.max(1, root.sheetBottom - root.sheetTop)
        x: band.center - width / 2
        y: root.sheetTop - band.y

        // Lean each band along the curve so its edges join the next one's.
        transform: Shear {
          origin.y: band.middle - root.sheetTop
          xFactor: (band.centerAt(root.pinch(band.middle + 1)) - band.centerAt(root.pinch(band.middle - 1))) / 2
        }
      }
    }
  }
}
