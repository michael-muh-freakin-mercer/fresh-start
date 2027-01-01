import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import qs.Commons

// Sticky notes that float above the windows of one workspace.
//
//   click          write on the note (Esc or a click elsewhere finishes)
//   hold and drag  move it
//   drag a bottom corner  resize it
//   x on hover     throw it away; so does leaving it empty
//
// Notes last as long as the windows they describe. They are saved under
// XDG_RUNTIME_DIR, named after this Hyprland session: a shell restart keeps
// them, a logout or reboot starts clean, and they never reach the dotfiles.
Item {
  id: root

  // Injected by the shell host.
  property var shell: null

  readonly property int noteWidth: 190
  readonly property int noteHeight: 110
  readonly property int minWidth: 130
  readonly property int minHeight: 80
  readonly property int maxLength: 2000

  property string editingId: ""
  property bool tuckedAway: false
  property bool loaded: false

  ListModel { id: notes }
  FontLoader { id: pen; source: Qt.resolvedUrl("fonts/Caveat.ttf") }

  function indexOf(noteId) {
    for (var i = 0; i < notes.count; i++)
      if (notes.get(i).noteId === noteId) return i
    return -1
  }

  function update(noteId, values) {
    var i = indexOf(noteId)
    if (i < 0) return
    for (var key in values) notes.setProperty(i, key, values[key])
    saveTimer.restart()
  }

  function remove(noteId) {
    if (editingId === noteId) editingId = ""
    var i = indexOf(noteId)
    if (i >= 0) notes.remove(i)
    saveTimer.restart()
  }

  function startEditing(noteId) {
    if (editingId === noteId) return
    finishEditing()
    editingId = noteId
  }

  function finishEditing() {
    var i = indexOf(editingId)
    var noteId = editingId
    editingId = ""
    if (i >= 0 && notes.get(i).body.trim() === "") remove(noteId)
  }

  function monitorShowing(workspaceId) {
    var monitors = Hyprland.monitors.values
    for (var i = 0; i < monitors.length; i++)
      if (monitors[i].activeWorkspace && monitors[i].activeWorkspace.id === workspaceId) return monitors[i]
    return Hyprland.focusedMonitor
  }

  // Top right, each new note a step down and left of the ones already there.
  function create(workspaceId, body) {
    var monitor = monitorShowing(workspaceId)
    var screen = Quickshell.screens.find(function(s) { return monitor && s.name === monitor.name })
    var already = 0
    for (var i = 0; i < notes.count; i++) if (notes.get(i).ws === workspaceId) already++
    var step = (already % 8) * 30
    var noteId = Date.now().toString(36) + Math.random().toString(36).slice(2, 6)
    notes.append({
      noteId: noteId,
      ws: workspaceId,
      px: (screen ? screen.width : 1280) - noteWidth - 28 - step,
      py: 52 + step,
      w: noteWidth,
      h: noteHeight,
      tilt: Math.round((Math.random() * 3 - 1.5) * 10) / 10,
      body: String(body).slice(0, maxLength)
    })
    tuckedAway = false
    saveTimer.restart()
    return noteId
  }

  ShellIpc {
    target: "michael.sticky-notes"

    // A blank note on this workspace, ready to type on.
    function write(): string {
      var monitor = Hyprland.focusedMonitor
      if (!monitor || !monitor.activeWorkspace) return "no workspace"
      root.finishEditing()
      root.startEditing(root.create(monitor.activeWorkspace.id, ""))
      return "ok"
    }

    // A finished note on a numbered workspace.
    function add(workspace: string, text: string): string {
      var id = parseInt(workspace, 10)
      if (!(id > 0) || text.trim() === "") return "usage: add <workspace number> <text>"
      root.create(id, text)
      return "ok"
    }

    // Tuck every note away, or bring them back.
    function toggle(): string {
      root.finishEditing()
      root.tuckedAway = !root.tuckedAway
      return root.tuckedAway ? "hidden" : "shown"
    }
  }

  // --- Saving ----------------------------------------------------------------

  function load(text) {
    if (loaded) return
    try {
      var saved = JSON.parse(text || "[]")
      for (var i = 0; i < saved.length; i++) {
        var n = saved[i]
        if (typeof n.body !== "string" || n.body.trim() === "") continue
        notes.append({
          noteId: String(n.noteId), ws: Number(n.ws), px: Number(n.px), py: Number(n.py),
          w: Math.max(minWidth, Number(n.w) || noteWidth),
          h: Math.max(minHeight, Number(n.h) || noteHeight),
          tilt: Number(n.tilt) || 0, body: n.body.slice(0, maxLength)
        })
      }
    } catch (e) {
      console.warn("[sticky-notes] could not read saved notes:", e)
    }
    loaded = true
  }

  function save() {
    if (!loaded) return
    var out = []
    for (var i = 0; i < notes.count; i++) {
      var n = notes.get(i)
      out.push({ noteId: n.noteId, ws: n.ws, px: n.px, py: n.py, w: n.w, h: n.h, tilt: n.tilt, body: n.body })
    }
    file.setText(JSON.stringify(out) + "\n")
  }

  FileView {
    id: file
    path: Quickshell.env("XDG_RUNTIME_DIR") + "/sticky-notes-" + Quickshell.env("HYPRLAND_INSTANCE_SIGNATURE") + ".json"
    atomicWrites: true
    printErrors: false
    onLoaded: root.load(text())
    onLoadFailed: root.load("")
    onSaveFailed: function(error) { console.warn("[sticky-notes] could not save:", error) }
  }

  Timer { id: saveTimer; interval: 300; onTriggered: root.save() }
  Component.onDestruction: if (saveTimer.running) root.save()

  Connections {
    target: Hyprland
    function onFocusedMonitorChanged() { root.finishEditing() }
  }

  // --- Drawing ---------------------------------------------------------------

  Variants {
    model: Quickshell.screens

    PanelWindow {
      id: panel
      required property var modelData

      readonly property var monitor: Hyprland.monitorFor(modelData)
      readonly property int workspaceId: monitor && monitor.activeWorkspace ? monitor.activeWorkspace.id : -1
      property bool editing: false
      // The notes on screen, for the input mask below.
      property var shownNotes: []

      onWorkspaceIdChanged: root.finishEditing()

      screen: modelData
      visible: notes.count > 0 && !root.tuckedAway
      anchors { top: true; bottom: true; left: true; right: true }
      color: "transparent"
      exclusionMode: ExclusionMode.Ignore

      WlrLayershell.namespace: "sticky-notes"
      WlrLayershell.layer: WlrLayer.Top
      WlrLayershell.keyboardFocus: editing ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

      // Only the notes take the pointer; everything around them goes to the
      // windows below. While writing, the whole screen does, so that a click
      // anywhere else finishes the note.
      mask: Region {
        item: panel.editing ? backdrop : null
        regions: noteRegions.instances
      }
      Variants {
        id: noteRegions
        model: panel.shownNotes
        Region { required property var modelData; item: modelData }
      }

      MouseArea {
        id: backdrop
        anchors.fill: parent
        enabled: panel.editing
        acceptedButtons: Qt.AllButtons
        onPressed: root.finishEditing()
      }

      Repeater {
        model: notes

        Item {
          id: note
          required property string noteId
          required property int ws
          required property real px
          required property real py
          required property real w
          required property real h
          required property real tilt
          required property string body

          readonly property bool shown: ws === panel.workspaceId
          readonly property bool editing: shown && root.editingId === noteId
          property bool dragging: false
          property bool resizing: false

          x: Math.round(Math.max(0, Math.min(px, panel.width - width)))
          y: Math.round(Math.max(0, Math.min(py, panel.height - height)))
          z: editing || dragging || resizing ? 1 : 0
          width: w
          // The chosen height, or more when the writing needs it.
          height: Math.max(h, writing.implicitHeight + writing.y + 18)
          visible: opacity > 0
          opacity: shown ? 1 : 0
          Behavior on opacity { NumberAnimation { duration: Style.duration(120); easing.type: Easing.OutCubic } }

          function syncMask() {
            var rest = panel.shownNotes.filter(function(n) { return n !== note })
            panel.shownNotes = shown ? rest.concat([note]) : rest
          }
          onShownChanged: {
            syncMask()
            if (shown && writing.text !== body) writing.text = body
          }
          onEditingChanged: {
            panel.editing = editing
            if (!editing) { writing.deselect(); return }
            writing.cursorPosition = writing.length
            Qt.callLater(writing.forceActiveFocus)
          }
          Component.onCompleted: {
            writing.text = body
            syncMask()
          }
          Component.onDestruction: {
            if (editing) panel.editing = false
            panel.shownNotes = panel.shownNotes.filter(function(n) { return n !== note })
          }

          HoverHandler { id: hover }

          Item {
            anchors.fill: parent
            // Straight while you write on it or resize it, a little crooked otherwise.
            rotation: note.editing || note.resizing ? 0 : note.tilt
            scale: note.dragging ? 1.03 : 1
            Behavior on rotation { NumberAnimation { duration: Style.duration(160); easing.type: Easing.OutCubic } }
            Behavior on scale { NumberAnimation { duration: Style.duration(120); easing.type: Easing.OutCubic } }

            // A soft shadow from three stacked sheets, so no blur is needed.
            Repeater {
              model: 3
              Rectangle {
                required property int index
                x: -index; y: 2 + index * (note.dragging ? 4 : 2)
                width: parent.width + index * 2
                height: parent.height
                radius: 3 + index
                color: Qt.rgba(0, 0, 0, 0.10)
              }
            }

            Rectangle {
              anchors.fill: parent
              radius: 2
              antialiasing: true
              gradient: Gradient {
                GradientStop { position: 0; color: "#ffe97a" }
                GradientStop { position: 1; color: "#ffdf5c" }
              }
            }

            // The sticky strip. It stays a handle while you write.
            Rectangle {
              width: parent.width
              height: 22
              radius: 2
              color: Qt.rgba(0.55, 0.40, 0, 0.10)
            }

            TextEdit {
              id: writing
              x: 14
              y: 28
              width: parent.width - 28
              textFormat: TextEdit.PlainText
              wrapMode: TextEdit.Wrap
              readOnly: !note.editing
              cursorVisible: note.editing && activeFocus
              selectByMouse: true
              color: "#2b2a26"
              selectionColor: "#c99a00"
              selectedTextColor: "#ffffff"
              font.family: pen.name
              font.pixelSize: 30
              font.weight: Font.DemiBold
              renderType: Text.QtRendering
              onTextChanged: {
                if (!note.editing) return
                if (length > root.maxLength) { remove(root.maxLength, length); return }
                root.update(note.noteId, { body: text })
              }
              Keys.onEscapePressed: root.finishEditing()
            }

            // Covers the whole note, or just the strip and margins' worth of
            // it at the top while writing, so the text can be selected.
            MouseArea {
              id: handle
              width: parent.width
              height: note.editing ? 26 : parent.height
              cursorShape: note.dragging ? Qt.ClosedHandCursor : Qt.PointingHandCursor
              preventStealing: true
              property point grabbedAt
              property point startedAt

              onPressed: function(mouse) {
                grabbedAt = mapToItem(backdrop, mouse.x, mouse.y)
                startedAt = Qt.point(note.x, note.y)
              }
              onPositionChanged: function(mouse) {
                if (!pressed) return
                var at = mapToItem(backdrop, mouse.x, mouse.y)
                var dx = at.x - grabbedAt.x, dy = at.y - grabbedAt.y
                if (!note.dragging && Math.abs(dx) + Math.abs(dy) < 6) return
                note.dragging = true
                root.update(note.noteId, {
                  px: Math.max(0, Math.min(startedAt.x + dx, panel.width - note.width)),
                  py: Math.max(0, Math.min(startedAt.y + dy, panel.height - note.height))
                })
              }
              onReleased: {
                if (note.dragging) note.dragging = false
                else root.startEditing(note.noteId)
              }
              onCanceled: note.dragging = false
            }

            // Both bottom corners resize, the opposite side staying put: a new
            // note sits against the right edge, with room only on its left.
            Repeater {
              model: [-1, 1]

              MouseArea {
                id: corner
                required property int modelData
                readonly property bool onRight: modelData > 0
                property point grabbedAt
                property rect startedAt

                x: onRight ? parent.width - width : 0
                y: parent.height - height
                width: 20
                height: 20
                cursorShape: onRight ? Qt.SizeFDiagCursor : Qt.SizeBDiagCursor
                preventStealing: true

                onPressed: function(mouse) {
                  grabbedAt = mapToItem(backdrop, mouse.x, mouse.y)
                  startedAt = Qt.rect(note.x, note.y, note.width, note.height)
                }
                onPositionChanged: function(mouse) {
                  if (!pressed) return
                  var at = mapToItem(backdrop, mouse.x, mouse.y)
                  var dx = at.x - grabbedAt.x, dy = at.y - grabbedAt.y
                  if (!note.resizing && Math.abs(dx) + Math.abs(dy) < 6) return
                  note.resizing = true
                  var right = startedAt.x + startedAt.width
                  var room = onRight ? panel.width - startedAt.x : right
                  var w = Math.round(Math.max(root.minWidth, Math.min(startedAt.width + dx * modelData, room)))
                  var h = Math.round(Math.max(root.minHeight, Math.min(startedAt.height + dy, panel.height - startedAt.y)))
                  root.update(note.noteId, { w: w, h: h, px: onRight ? startedAt.x : right - w, py: startedAt.y })
                }
                onReleased: {
                  if (note.resizing) note.resizing = false
                  else root.startEditing(note.noteId)
                }
                onCanceled: note.resizing = false

                // Two short strokes across the corner.
                Repeater {
                  model: [4, 7]
                  Rectangle {
                    required property int modelData
                    x: (corner.onRight ? corner.width - modelData : modelData) - width / 2
                    y: corner.height - modelData - height / 2
                    width: modelData * 2
                    height: 1.5
                    rotation: corner.onRight ? -45 : 45
                    antialiasing: true
                    color: "#2b2a26"
                    opacity: note.resizing ? 0.8 : hover.hovered && !note.dragging ? 0.45 : 0
                    Behavior on opacity { NumberAnimation { duration: Style.duration(100) } }
                  }
                }
              }
            }

            Text {
              anchors { right: parent.right; top: parent.top; rightMargin: 7; topMargin: -1 }
              textFormat: Text.PlainText
              text: "×"
              color: "#2b2a26"
              opacity: !hover.hovered || note.dragging ? 0 : closeArea.containsMouse ? 1 : 0.5
              font.pixelSize: 20
              Behavior on opacity { NumberAnimation { duration: Style.duration(100) } }
              MouseArea {
                id: closeArea
                anchors { fill: parent; margins: -4 }
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.remove(note.noteId)
              }
            }
          }
        }
      }
    }
  }
}
