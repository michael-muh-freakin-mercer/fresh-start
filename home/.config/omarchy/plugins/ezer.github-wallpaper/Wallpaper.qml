import QtQuick
import QtQuick.Effects
import Quickshell
import qs.Commons
import qs.Commons as Commons

// Draws the GitHub contributions calendar. Geometry still mirrors the old
// standalone widget so the design canvas stays 1920x1200; the backdrop is
// painted here instead of coming from a generated PNG.
Item {
  id: root

  property var calendar: ({})
  property var settings: ({})
  property int hovered: -1
  // Where the footer is drawn. It sits outside the glass panel, so the service
  // moves it out of the part that gets warped into the bar.
  property Item footerHost: root

  // The glass panel's bounds, with a margin so its edges stay smooth in motion.
  readonly property rect panelRect: Qt.rect((geo.panelX || 0) - 2, (geo.panelY || 0) - 2,
                                            (geo.panelW || 0) + 4, (geo.panelH || 0) + 4)

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }

  // How many months of history to show (1-12). 12 keeps GitHub's full year.
  readonly property int months: {
    var n = settings.months !== undefined ? Number(settings.months) : 12;
    return Math.max(1, Math.min(12, isNaN(n) ? 12 : Math.round(n)));
  }
  // First ISO date shown, or "" for the full year.
  readonly property string cutoffDate: computeCutoff()
  readonly property var weeks: buildVisibleWeeks()
  readonly property int ncols: weeks.length
  readonly property int shownTotal: computeShownTotal()

  // Frosted panel behind the calendar. Hyprland blurs the wallpaper behind it
  // (layer rule in ~/.config/hypr/github-wallpaper.lua).
  readonly property bool showGlass: settings.glass !== false

  // One logical scale for every screen: 1920x1200 is the design canvas.
  readonly property real s: Math.min(width / 1920, height / 1200)
  readonly property real gap: (settings.gap !== undefined ? Number(settings.gap) : 6) * s
  readonly property real widthFactor: {
    var value = settings.grid_width_factor !== undefined
      ? Number(settings.grid_width_factor) : 0.80;
    return Math.min(0.95, Math.max(0.30, isNaN(value) ? 0.80 : value));
  }
  readonly property real offsetX: (settings.offset_x !== undefined ? Number(settings.offset_x) : 0) * s
  readonly property real offsetY: (settings.offset_y !== undefined ? Number(settings.offset_y) : 0) * s

  readonly property bool showAvatar: settings.show_avatar !== false
  readonly property string avatarSource: (showAvatar && calendar && calendar.avatar_path)
    ? Util.fileUrl(String(calendar.avatar_path)) : ""
  readonly property bool showRepos: settings.show_repos !== false
  readonly property int reposCount: {
    var n = settings.repos_count !== undefined ? Number(settings.repos_count) : 2;
    return Math.max(1, Math.min(4, isNaN(n) ? 2 : Math.round(n)));
  }
  readonly property string reposSource: settings.repos_source ? String(settings.repos_source) : "recent"
  readonly property bool includePrivate: settings.include_private !== false
  readonly property var visibleRepos: buildVisibleRepos()

  readonly property var locale: Qt.locale(Commons.I18n.formatLocale)

  readonly property var geo: computeGeo()
  readonly property var cells: buildCells()
  readonly property var monthLabels: buildMonths()
  readonly property var hoveredCell: (hovered >= 0 && hovered < cells.length) ? cells[hovered] : null

  readonly property real gridX: geo.gridX !== undefined ? geo.gridX : 0
  readonly property real gridY: geo.gridY !== undefined ? geo.gridY : 0
  readonly property real gridW: geo.gridW !== undefined ? geo.gridW : 0
  readonly property real gridH: geo.gridH !== undefined ? geo.gridH : 0
  readonly property real reposX: geo.reposX !== undefined ? geo.reposX : 0
  readonly property real reposY: geo.reposY !== undefined ? geo.reposY : 0
  readonly property real reposW: geo.reposW !== undefined ? geo.reposW : 0
  readonly property real reposH: geo.reposH !== undefined ? geo.reposH : 0

  // GitHub palette, kept for fidelity with the original wallpaper.
  readonly property color pageColor: "#ffffff"
  readonly property color mutedColor: "#7d8590"
  readonly property color subtleColor: "#6e7681"
  readonly property color faintColor: "#484f58"
  readonly property color linkColor: "#58a6ff"
  readonly property color bodyColor: "#8b949e"
  readonly property color borderColor: "#30363d"
  // Translucent so repo cards read as glass over any theme's wallpaper.
  readonly property color cardColor: Qt.rgba(13 / 255, 17 / 255, 23 / 255, 0.55)
  readonly property color cardHoverColor: Qt.rgba(22 / 255, 27 / 255, 34 / 255, 0.75)

  function formatDate(isoDate) {
    if (!isoDate || isoDate.length < 10)
      return String(isoDate || "");
    var parts = String(isoDate).split("-");
    var year = parseInt(parts[0], 10);
    var month = parseInt(parts[1], 10) - 1;
    var day = parseInt(parts[2], 10);
    if (isNaN(year) || isNaN(month) || month < 0 || month > 11 || isNaN(day))
      return String(isoDate);
    var date = new Date(year, month, day);
    if (isNaN(date.getTime()))
      return String(isoDate);
    return date.toLocaleDateString(root.locale, Locale.LongFormat);
  }

  function pad2(n) {
    return n < 10 ? "0" + n : String(n);
  }

  function computeCutoff() {
    if (months >= 12 || !calendar || !calendar.end)
      return "";
    var parts = String(calendar.end).split("-");
    var year = parseInt(parts[0], 10);
    var month = parseInt(parts[1], 10) - 1;
    var day = parseInt(parts[2], 10);
    if (isNaN(year) || isNaN(month) || isNaN(day))
      return "";
    // "Last 3 months" ending Dec 6 starts on Sep 7.
    var start = new Date(year, month - months, day + 1);
    return start.getFullYear() + "-" + pad2(start.getMonth() + 1) + "-" + pad2(start.getDate());
  }

  function buildVisibleWeeks() {
    var all = (calendar && calendar.weeks) ? calendar.weeks : [];
    if (cutoffDate === "")
      return all;
    var list = [];
    for (var i = 0; i < all.length; i++) {
      var days = all[i].days || [];
      var kept = [];
      var any = false;
      for (var j = 0; j < 7; j++) {
        var d = days[j];
        // ISO dates compare correctly as strings.
        var keep = d && d.date && String(d.date) >= cutoffDate;
        kept.push(keep ? d : null);
        if (keep)
          any = true;
      }
      if (any)
        list.push({ days: kept });
    }
    return list;
  }

  function computeShownTotal() {
    if (cutoffDate === "")
      return Number(calendar ? calendar.total : 0) || 0;
    var sum = 0;
    for (var i = 0; i < weeks.length; i++) {
      var days = weeks[i].days;
      for (var j = 0; j < days.length; j++) {
        if (days[j])
          sum += Number(days[j].count) || 0;
      }
    }
    return sum;
  }

  function safeUrl(value) {
    var url = String(value || "");
    return /^https?:\/\//i.test(url) ? url : "";
  }

  function buildVisibleRepos() {
    if (!showRepos || !calendar)
      return [];
    var pinned = calendar.pinned_repos || [];
    var recent = calendar.recent_repos || [];
    var pool = [];

    if (reposSource === "custom" && Array.isArray(settings.custom_repos) && settings.custom_repos.length > 0) {
      var byKey = {};
      var combined = pinned.concat(recent);
      for (var i = 0; i < combined.length; i++) {
        var r = combined[i];
        if (!r || !r.name)
          continue;
        byKey[String(r.name).toLowerCase()] = r;
        if (r.name_with_owner)
          byKey[String(r.name_with_owner).toLowerCase()] = r;
      }
      for (var j = 0; j < settings.custom_repos.length; j++) {
        var wanted = String(settings.custom_repos[j] || "").trim().toLowerCase();
        if (wanted && byKey[wanted])
          pool.push(byKey[wanted]);
      }
    } else if (reposSource === "pinned") {
      pool = pinned.length > 0 ? pinned : recent;
    } else {
      pool = recent.length > 0 ? recent : pinned;
    }

    var filtered = [];
    for (var k = 0; k < pool.length; k++) {
      var repo = pool[k];
      if (!repo)
        continue;
      if (!includePrivate && repo.is_private)
        continue;
      filtered.push(repo);
      if (filtered.length >= reposCount)
        break;
    }
    return filtered;
  }

  function computeGeo() {
    if (ncols <= 0 || width <= 0 || height <= 0)
      return {};

    // Few columns (e.g. 3 months) would make width-based cells huge, so the
    // grid is also capped to about a third of the screen height.
    var cellByWidth = (width * widthFactor - (ncols - 1) * gap) / ncols;
    var cellByHeight = (height * 0.36 - 6 * gap) / 7;
    var cell = Math.max(6, Math.floor(Math.min(cellByWidth, cellByHeight)));
    var pitch = cell + gap;
    var gridWidth = ncols * pitch - gap;
    var gridHeight = 7 * pitch - gap;
    var dayLabelWidth = Math.min(cell * 2.4, 56 * s);
    var totalWidth = dayLabelWidth + gridWidth;
    var titleHeight = 160 * s;
    var hasRepos = visibleRepos.length > 0;
    var gapTitleRepos = hasRepos ? 26 * s : 0;
    var reposHeight = hasRepos ? 132 * s : 0;
    var gapReposGrid = hasRepos ? 44 * s : 48 * s;
    var legendHeight = 42 * s;
    var contentHeight = titleHeight + gapTitleRepos + reposHeight + gapReposGrid + gridHeight + legendHeight;
    var top = Math.max(48 * s, (height - contentHeight) / 2) + offsetY;
    var xGrid = (width - totalWidth) / 2 + dayLabelWidth + offsetX;
    var reposYPos = top + titleHeight + gapTitleRepos;
    var gridYPos = reposYPos + reposHeight + gapReposGrid;

    return {
      cell: cell,
      gap: gap,
      pitch: pitch,
      radius: Math.max(2, 2.5 * s),
      gridW: gridWidth,
      gridH: gridHeight,
      gridX: xGrid,
      gridY: gridYPos,
      titleX: xGrid,
      titleTop: top,
      reposX: xGrid,
      reposY: reposYPos,
      reposW: gridWidth,
      reposH: reposHeight,
      legendY: gridYPos + gridHeight + 28 * s,
      // Glass panel: wraps title, cards, grid and legend ("More" sits right).
      panelX: xGrid - dayLabelWidth - 40 * s,
      panelY: top - 36 * s,
      panelW: dayLabelWidth + gridWidth + 64 * s + 80 * s,
      panelH: (gridYPos + gridHeight + 28 * s + 15 * s) - top + 36 * s + 36 * s,
      s: s
    };
  }

  function levelColor(level) {
    switch (level) {
    case "FIRST_QUARTILE": return "#0e4429";
    case "SECOND_QUARTILE": return "#006d32";
    case "THIRD_QUARTILE": return "#26a641";
    case "FOURTH_QUARTILE": return "#39d353";
    default: return "#161b22";
    }
  }

  function buildCells() {
    var layout = geo;
    var list = [];
    if (!layout.cell)
      return list;

    for (var col = 0; col < weeks.length; col++) {
      var days = weeks[col].days || [];
      for (var row = 0; row < 7; row++) {
        var day = days[row];
        if (!day)
          continue;
        list.push({
          x: layout.gridX + col * layout.pitch,
          y: layout.gridY + row * layout.pitch,
          size: layout.cell,
          count: Number(day.count) || 0,
          level: day.level || "NONE",
          color: levelColor(day.level || "NONE"),
          date: day.date,
          label: formatDate(day.date),
          index: list.length
        });
      }
    }
    return list;
  }

  function buildMonths() {
    var layout = geo;
    var list = [];
    if (!layout.cell)
      return list;

    // Label every column where a new month first shows up, the way GitHub
    // does: the label belongs to the column containing the 1st.
    var previous = -1;
    for (var col = 0; col < weeks.length; col++) {
      var days = weeks[col].days || [];
      for (var row = 0; row < 7; row++) {
        var day = days[row];
        if (!day || !day.date)
          continue;
        var month = parseInt(String(day.date).substring(5, 7), 10) - 1;
        if (isNaN(month) || month === previous)
          continue;
        previous = month;
        list.push({
          x: layout.gridX + col * layout.pitch,
          y: layout.gridY - 26 * s,
          text: root.locale.monthName(month, Locale.ShortFormat)
        });
      }
    }
    return list;
  }

  function formatNumber(value) {
    return Commons.I18n.formatNumber(Number(value) || 0);
  }

  onCalendarChanged: hovered = -1
  onWeeksChanged: hovered = -1

  // No full-screen backdrop: the theme's own wallpaper shows through. Only
  // this panel is tinted; its alpha (0.35) is above the layer rule's
  // ignore_alpha (0.2), so Hyprland blurs the wallpaper behind it and nowhere else.
  Rectangle {
    visible: root.showGlass && root.geo.panelW !== undefined
    x: root.geo.panelX || 0
    y: root.geo.panelY || 0
    width: root.geo.panelW || 0
    height: root.geo.panelH || 0
    radius: 24 * root.s
    color: Qt.rgba(10 / 255, 14 / 255, 20 / 255, 0.35)
    border.color: Qt.rgba(1, 1, 1, 0.10)
    border.width: Math.max(1, 1 * root.s)
  }

  // ------------------------------------------------------------------ title
  Item {
    id: headerRow
    x: root.geo.titleX !== undefined ? root.geo.titleX : 0
    y: root.geo.titleTop !== undefined ? root.geo.titleTop : 0
    width: root.gridW
    height: 160 * root.s

    property real avatarSize: root.avatarSource !== "" ? 96 * root.s : 0
    property real textOffset: root.avatarSource !== "" ? (avatarSize + 24 * root.s) : 0

    Item {
      id: avatarBox
      visible: root.avatarSource !== ""
      x: 0
      y: (parent.height - height) / 2
      width: headerRow.avatarSize
      height: headerRow.avatarSize

      Rectangle {
        id: avatarMask
        anchors.fill: parent
        radius: width / 2
        color: "#ffffff"
        visible: false
        layer.enabled: true
      }

      Image {
        id: avatarImage
        anchors.fill: parent
        source: root.avatarSource
        fillMode: Image.PreserveAspectCrop
        smooth: true
        mipmap: true
        visible: false
      }

      MultiEffect {
        anchors.fill: avatarImage
        source: avatarImage
        maskEnabled: true
        maskSource: avatarMask
        visible: avatarImage.status === Image.Ready
      }

      Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: "transparent"
        border.color: root.borderColor
        border.width: Math.max(1, 2 * root.s)
      }
    }

    Text {
      x: headerRow.textOffset
      y: 4 * root.s
      textFormat: Text.PlainText
      text: "@" + (root.calendar && root.calendar.username ? String(root.calendar.username) : "github")
      color: root.mutedColor
      font.family: "JetBrainsMono NF"
      font.pixelSize: 24 * root.s
      font.letterSpacing: 2.5 * root.s
    }

    Text {
      x: headerRow.textOffset
      y: 36 * root.s
      width: root.gridW - x
      textFormat: Text.PlainText
      text: strings.tn("header.contributions", root.shownTotal)
        .arg(root.formatNumber(root.shownTotal))
      color: root.pageColor
      font.family: "Noto Sans"
      font.pixelSize: 72 * root.s
      // A narrow grid (few months) shrinks the title instead of cutting it.
      fontSizeMode: Text.HorizontalFit
      minimumPixelSize: Math.max(12, 36 * root.s)
      font.weight: Font.Black
      font.letterSpacing: -1.6 * root.s
      elide: Text.ElideRight
    }

    Text {
      x: headerRow.textOffset
      y: 124 * root.s
      textFormat: Text.PlainText
      text: root.months < 12
        ? strings.tn("header.periodMonths", root.months).replace("%1", root.formatNumber(root.months))
        : strings.t("header.period")
      color: root.subtleColor
      font.family: "Noto Sans"
      font.pixelSize: 21 * root.s
    }
  }

  // ------------------------------------------------------------- repo cards
  Item {
    id: reposRow
    visible: root.visibleRepos.length > 0
    x: root.reposX
    y: root.reposY
    width: root.reposW
    height: root.reposH

    property real cardGap: 18 * root.s
    property int count: root.visibleRepos.length
    property real cardWidth: count > 0 ? (width - cardGap * (count - 1)) / count : 0

    Repeater {
      model: root.visibleRepos
      delegate: Rectangle {
        id: repoCard
        required property var modelData
        required property int index

        x: index * (reposRow.cardWidth + reposRow.cardGap)
        y: 0
        width: reposRow.cardWidth
        height: reposRow.height
        radius: 8 * root.s
        color: cardMouse.containsMouse ? root.cardHoverColor : root.cardColor
        border.color: cardMouse.containsMouse ? root.linkColor : root.borderColor
        border.width: Math.max(1, 1.2 * root.s)

        MouseArea {
          id: cardMouse
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onClicked: {
            var url = root.safeUrl(repoCard.modelData.url);
            if (url !== "")
              Qt.openUrlExternally(url);
          }
        }

        // Top row: GitHub repo icon + repo name
        Item {
          id: cardHeader
          x: 18 * root.s
          y: 14 * root.s
          width: parent.width - 36 * root.s
          height: 24 * root.s

          Canvas {
            id: repoIcon
            x: 0
            y: (parent.height - height) / 2
            width: 16 * root.s
            height: 16 * root.s
            onPaint: {
              var ctx = getContext("2d");
              ctx.reset();
              var w = width;
              var h = height;
              ctx.strokeStyle = "#8b949e";
              ctx.lineWidth = Math.max(1.2, 1.5 * root.s);
              ctx.lineJoin = "round";
              ctx.strokeRect(w * 0.18, h * 0.12, w * 0.64, h * 0.76);
              ctx.beginPath();
              ctx.moveTo(w * 0.18, h * 0.68);
              ctx.lineTo(w * 0.82, h * 0.68);
              ctx.stroke();
            }
          }

          Text {
            x: repoIcon.width + 8 * root.s
            y: (parent.height - height) / 2
            width: parent.width - x
            textFormat: Text.PlainText
            text: String(repoCard.modelData.name || "")
            color: root.linkColor
            font.family: "Noto Sans"
            font.pixelSize: 17 * root.s
            font.weight: Font.DemiBold
            elide: Text.ElideRight
          }
        }

        // Middle: truncated description with "..."
        Text {
          x: 18 * root.s
          y: cardHeader.y + cardHeader.height + 8 * root.s
          width: parent.width - 36 * root.s
          textFormat: Text.PlainText
          text: repoCard.modelData.description && String(repoCard.modelData.description).length > 0
                ? String(repoCard.modelData.description) : strings.t("repo.noDescription")
          color: root.bodyColor
          font.family: "Noto Sans"
          font.pixelSize: 14 * root.s
          lineHeight: 1.25
          wrapMode: Text.WordWrap
          maximumLineCount: 2
          elide: Text.ElideRight
        }

        // Bottom row: language dot + name, stars
        Row {
          x: 18 * root.s
          y: parent.height - height - 14 * root.s
          spacing: 18 * root.s

          Row {
            visible: !!(repoCard.modelData.language && String(repoCard.modelData.language).length > 0)
            spacing: 6 * root.s

            Rectangle {
              width: 11 * root.s
              height: 11 * root.s
              radius: width / 2
              anchors.verticalCenter: parent.verticalCenter
              color: String(repoCard.modelData.language_color || "#8b949e")
            }

            Text {
              textFormat: Text.PlainText
              text: String(repoCard.modelData.language || "")
              color: root.bodyColor
              font.family: "Noto Sans"
              font.pixelSize: 13 * root.s
              anchors.verticalCenter: parent.verticalCenter
            }
          }

          Row {
            spacing: 5 * root.s

            Text {
              textFormat: Text.PlainText
              text: "☆"
              color: root.bodyColor
              font.family: "Noto Sans"
              font.pixelSize: 14 * root.s
              anchors.verticalCenter: parent.verticalCenter
            }

            Text {
              textFormat: Text.PlainText
              text: root.formatNumber(repoCard.modelData.stars !== undefined ? repoCard.modelData.stars : 0)
              color: root.bodyColor
              font.family: "Noto Sans"
              font.pixelSize: 13 * root.s
              anchors.verticalCenter: parent.verticalCenter
            }
          }
        }
      }
    }
  }

  // ------------------------------------------------------------ month labels
  Repeater {
    model: root.monthLabels
    delegate: Text {
      required property var modelData
      x: modelData.x
      y: modelData.y
      textFormat: Text.PlainText
      text: modelData.text
      color: root.bodyColor
      font.family: "Noto Sans"
      font.pixelSize: 16 * root.s
    }
  }

  // ---------------------------------------------------------- weekday labels
  Repeater {
    model: [1, 3, 5]
    delegate: Text {
      required property var modelData
      x: root.gridX - 10 * root.s - width
      y: root.gridY + modelData * root.geo.pitch + (root.geo.cell - height) / 2
      textFormat: Text.PlainText
      text: root.locale.dayName(modelData, Locale.ShortFormat)
      color: root.subtleColor
      font.family: "Noto Sans"
      font.pixelSize: 15 * root.s
      horizontalAlignment: Text.AlignRight
    }
  }

  // ----------------------------------------------------------------- cells
  Repeater {
    model: root.cells
    delegate: Rectangle {
      required property var modelData

      x: modelData.x
      y: modelData.y
      width: modelData.size
      height: modelData.size
      radius: root.geo.radius
      color: modelData.color
      border.width: root.hovered === modelData.index ? Math.max(1, 1.4 * root.s) : 0
      border.color: "#f0f6fc"

      MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onEntered: root.hovered = modelData.index
        onExited: if (root.hovered === modelData.index) root.hovered = -1
      }
    }
  }

  // ---------------------------------------------------------------- legend
  Item {
    id: swatchRow
    x: root.gridX + root.gridW - width
    y: root.geo.legendY !== undefined ? root.geo.legendY : 0
    width: 5 * swatchSize + 4 * swatchGap
    height: swatchSize
    property real swatchSize: 15 * root.s
    property real swatchGap: 5 * root.s

    Repeater {
      model: ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]
      delegate: Rectangle {
        required property var modelData
        required property int index
        x: index * (swatchRow.swatchSize + swatchRow.swatchGap)
        width: swatchRow.swatchSize
        height: swatchRow.swatchSize
        radius: Math.max(2, 2.5 * root.s)
        color: modelData
        border.color: root.borderColor
        border.width: 1
      }
    }
  }

  Text {
    anchors.right: swatchRow.left
    anchors.rightMargin: 8 * root.s
    anchors.verticalCenter: swatchRow.verticalCenter
    textFormat: Text.PlainText
    text: strings.t("legend.less")
    color: root.subtleColor
    font.family: "Noto Sans"
    font.pixelSize: 16 * root.s
  }

  Text {
    anchors.left: swatchRow.right
    anchors.leftMargin: 14 * root.s
    anchors.verticalCenter: swatchRow.verticalCenter
    textFormat: Text.PlainText
    text: strings.t("legend.more")
    color: root.subtleColor
    font.family: "Noto Sans"
    font.pixelSize: 16 * root.s
  }

  // ---------------------------------------------------------------- footer
  Text {
    parent: root.footerHost
    x: root.width - implicitWidth - 56 * root.s
    y: root.height - implicitHeight - 30 * root.s
    textFormat: Text.PlainText
    text: "github.com/" + (root.calendar && root.calendar.username ? String(root.calendar.username) : "")
          + " · " + strings.t("footer.updated", "updated %1")
            .arg(root.formatDate(root.calendar ? (root.calendar.updated_at || root.calendar.end) : ""))
    color: root.faintColor
    font.family: "JetBrainsMono NF"
    font.pixelSize: 14 * root.s
  }

  // --------------------------------------------------------------- tooltip
  Rectangle {
    id: tooltip
    z: 100
    property var cell: root.hoveredCell
    visible: cell !== null
    width: tipRow.implicitWidth + 22 * root.s
    height: tipRow.implicitHeight + 14 * root.s
    x: cell ? Math.max(8 * root.s, Math.min(root.width - width - 8 * root.s,
                                             cell.x + cell.size / 2 - width / 2)) : 0
    y: cell ? ((cell.y - height - 10 * root.s > 8 * root.s)
              ? cell.y - height - 10 * root.s
              : cell.y + cell.size + 10 * root.s) : 0
    color: "#1b2129"
    border.color: "#3d444d"
    border.width: Math.max(1, 1 * root.s)
    radius: 6 * root.s

    Row {
      id: tipRow
      anchors.centerIn: parent
      spacing: 0

      Text {
        textFormat: Text.PlainText
        text: tooltip.cell
          ? strings.tn("tooltip.contributions", tooltip.cell.count)
              .arg(root.formatNumber(tooltip.cell.count))
          : ""
        color: "#39d353"
        font.family: "Noto Sans"
        font.pixelSize: Math.max(11, 15 * root.s)
      }

      Text {
        textFormat: Text.PlainText
        text: tooltip.cell ? " " + strings.t("tooltip.on", "on %1").arg(tooltip.cell.label) : ""
        color: "#e6edf3"
        font.family: "Noto Sans"
        font.pixelSize: Math.max(11, 15 * root.s)
      }
    }
  }
}
