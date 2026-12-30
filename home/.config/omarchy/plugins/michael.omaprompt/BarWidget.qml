import QtQuick
import qs.Commons
import qs.Ui

// Bar icon for OmaPrompt. A click only launches the `omaprompt` command;
// all the work (input box, API call, clipboard, notifications) happens there.
BarWidget {
  id: root
  moduleName: "michael.omaprompt"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "\u{F0068}"  // nf-md-auto_fix (magic wand)
    tooltipText: strings.t("tooltip")
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton) root.bar.run("omaprompt")
    }
  }
}
