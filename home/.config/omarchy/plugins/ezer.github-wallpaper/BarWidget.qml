import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Bar icon that tucks the contributions calendar away and brings it back.
BarWidget {
  id: root
  moduleName: "ezer.github-wallpaper"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight
  visible: !!service && service.active

  readonly property var service: bar && bar.shell ? bar.shell.serviceFor(moduleName) : null
  readonly property bool collapsed: !!service && service.collapsed

  // Swells for a moment as the calendar goes in or comes out.
  readonly property real gulp: {
    var t = service ? (service.progress - 0.7) / 0.3 : 0
    return t > 0 && t < 1 ? Math.sin(Math.PI * t) : 0
  }

  // Tell the calendar on this screen where its icon is. The bar's window runs
  // along one screen edge, so only bottom and right bars need an offset.
  function reportTarget() {
    var window = root.QsWindow.window
    if (!service || !window || !window.screen) return
    var point = root.mapToItem(null, root.width / 2, root.height / 2)
    var position = bar ? String(bar.position || "top") : "top"
    if (position === "bottom") point.y += window.screen.height - window.height
    if (position === "right") point.x += window.screen.width - window.width
    service.setTarget(window.screen.name, point.x, point.y)
  }

  Connections {
    target: root.service
    function onTargetsRequested() { root.reportTarget() }
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰊤"
    dimmed: root.collapsed
    scale: 1 + 0.25 * root.gulp
    tooltipText: root.collapsed ? strings.t("bar.show") : strings.t("bar.hide")
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton && root.service) root.service.toggle()
    }
  }
}
