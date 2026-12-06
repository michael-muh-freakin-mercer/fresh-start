import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons

// Draws the GitHub contributions calendar on a layer-shell surface in the
// Bottom layer: above Omarchy's wallpaper (Background layer), below every
// normal window, with no keyboard focus and no taskbar/window-switcher entry.
//
// The data pipeline stays in the existing Python helper: this service only
// reads the JSON it writes and asks it to refresh, so the interactive layer
// lives inside the long-running Omarchy shell instead of a second Quickshell.
Item {
  id: root

  // Injected by the shell host.
  property var shell: null
  property string omarchyPath: Quickshell.env("OMARCHY_PATH")

  readonly property string home: Quickshell.env("HOME")
  readonly property string dataPath: home + "/.cache/github-wallpaper/contributions.json"
  readonly property string settingsPath: home + "/.config/github-wallpaper/widget.json"
  readonly property string themePath: home + "/.local/state/omarchy/current/theme.name"
  readonly property string refreshScript: home + "/.local/share/github-wallpaper/run.sh"

  property var calendar: ({})
  property var settings: ({})

  // widget.json may set "active_theme": "" to show the calendar on every theme.
  // Default matches the Github Green theme this wallpaper was designed for.
  readonly property string requiredTheme: {
    var value = root.settings && root.settings.active_theme !== undefined
      ? String(root.settings.active_theme) : "github-green";
    return value.trim();
  }
  readonly property string currentTheme: String(themeWatcher.text || "").trim()
  readonly property bool active: requiredTheme === "" || currentTheme === requiredTheme

  property string lastUpdated: ""

  function parseObject(text) {
    try {
      var value = JSON.parse(text || "{}");
      return value && typeof value === "object" && !Array.isArray(value) ? value : null;
    } catch (error) {
      return null;
    }
  }

  function applyData() {
    var parsed = parseObject(dataView.text());
    if (!parsed || !parsed.weeks)
      return;
    if (parsed.updated_at === lastUpdated)
      return;
    lastUpdated = parsed.updated_at || "";
    calendar = parsed;
    console.log("[github-wallpaper] calendar updated:", lastUpdated,
                "total", parsed.total, "weeks", parsed.weeks.length);
  }

  function applySettings() {
    settings = parseObject(settingsView.text()) || ({});
  }

  // Ask the Python helper for fresh data. --no-apply keeps the desktop
  // wallpaper alone: this layer paints the calendar over it.
  function refresh() {
    if (!active || refreshProcess.running)
      return;
    refreshProcess.running = true;
  }

  // Read the active theme name reactively so switching themes hides or shows
  // the layer without restarting the shell.
  Commons.WatchedFile {
    id: themeWatcher
    path: root.themePath
  }

  FileView {
    id: dataView
    path: root.dataPath
    watchChanges: true
    printErrors: false
    onLoaded: root.applyData()
    onFileChanged: reload()
  }

  FileView {
    id: settingsView
    path: root.settingsPath
    watchChanges: true
    printErrors: false
    onLoaded: root.applySettings()
    onFileChanged: reload()
  }

  // Some editors replace files via rename, which can drop inotify watches.
  // A cheap poll keeps the layer in sync without flicker.
  Timer {
    interval: 5000
    running: root.active
    repeat: true
    onTriggered: {
      dataView.reload();
      settingsView.reload();
    }
  }

  // Refresh the data on activation and every 30 minutes while visible.
  Timer {
    id: refreshDelay
    interval: 4000
    repeat: false
    onTriggered: root.refresh()
  }

  Timer {
    interval: 30 * 60 * 1000
    running: root.active
    repeat: true
    onTriggered: root.refresh()
  }

  onActiveChanged: if (active) refreshDelay.restart()
  Component.onCompleted: if (active) refreshDelay.start()

  Process {
    id: refreshProcess
    command: [root.refreshScript, "--no-apply"]
    stdout: StdioCollector {
      onStreamFinished: {
        var out = String(text || "").trim();
        if (out !== "") console.log("[github-wallpaper] " + out);
      }
    }
    stderr: StdioCollector {
      onStreamFinished: {
        var out = String(text || "").trim();
        if (out !== "") console.log("[github-wallpaper] " + out);
      }
    }
    onExited: function(exitCode) {
      if (exitCode !== 0)
        console.log("[github-wallpaper] refresh exited with code", exitCode);
    }
  }

  Variants {
    model: Quickshell.screens

    PanelWindow {
      id: panel
      required property var modelData

      screen: modelData
      visible: root.active
      anchors {
        top: true
        bottom: true
        left: true
        right: true
      }

      color: "transparent"
      exclusionMode: ExclusionMode.Ignore

      WlrLayershell.namespace: "github-wallpaper"
      WlrLayershell.layer: WlrLayer.Bottom
      WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

      Wallpaper {
        id: content
        anchors.fill: parent
        calendar: root.calendar
        settings: root.settings
      }

      // Only the grid and repo cards accept pointer input. Everywhere else
      // the desktop behaves as if the layer were not there at all.
      mask: Region {
        Region {
          x: Math.round(content.gridX || 0)
          y: Math.round(content.gridY || 0)
          width: Math.round(content.gridW || 0)
          height: Math.round(content.gridH || 0)
        }
        Region {
          x: Math.round(content.reposX || 0)
          y: Math.round(content.reposY || 0)
          width: Math.round(content.reposW || 0)
          height: Math.round(content.reposH || 0)
        }
      }
    }
  }
}
