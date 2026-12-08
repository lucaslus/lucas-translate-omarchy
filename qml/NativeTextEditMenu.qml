import QtQuick
import QtQuick.Controls
import qs.Commons as Commons
import qs.Ui as Ui
import "Strings.js" as Strings
import "Typography.js" as Typography

Menu {
    id: root
    objectName: "nativeTextEditMenu"
    required property var editor
    required property string language
    property bool masked: false
    readonly property bool editable: !editor.readOnly
    readonly property bool hasSelection: editor.selectionEnd > editor.selectionStart
    readonly property color foreground: Commons.Color.popups.text

    popupType: Popup.Item
    focus: true
    margins: 0
    padding: Commons.Style.space(4)
    implicitWidth: Math.max(Commons.Style.space(144), implicitContentWidth + leftPadding + rightPadding)

    background: Ui.BorderSurface {
        color: Commons.Color.popups.background
        radius: Commons.Style.cornerRadius
        borderSpec: Commons.Border.surfaceSpec("popups", "border", Commons.Color.popups.border, Commons.Style.normalBorderWidth)
    }

    delegate: MenuItem {
        id: row
        implicitHeight: Commons.Style.spacing.popupRowHeight
        leftPadding: Commons.Style.space(8)
        rightPadding: leftPadding
        topPadding: 0
        bottomPadding: 0
        font.family: Typography.family
        font.pixelSize: Commons.Style.font.body
        contentItem: Text {
            text: row.text
            textFormat: Text.PlainText
            font: row.font
            color: root.foreground
            opacity: row.enabled ? 1 : 0.5
            horizontalAlignment: row.mirrored ? Text.AlignRight : Text.AlignLeft
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: Commons.Style.cornerRadius
            color: row.enabled && (row.highlighted || row.hovered) ? Commons.Style.hoverFill : "transparent"
        }
    }

    component Divider: MenuSeparator {
        padding: Commons.Style.space(2)
        contentItem: Rectangle {
            implicitHeight: Commons.Style.space(1)
            color: Commons.Color.popups.border
        }
    }

    Action {
        text: Strings.text("undo", root.language)
        enabled: root.editable && root.editor.canUndo
        onTriggered: root.editor.undo()
    }
    Action {
        text: Strings.text("redo", root.language)
        enabled: root.editable && root.editor.canRedo
        onTriggered: root.editor.redo()
    }
    Divider {}
    Action {
        text: Strings.text("cut", root.language)
        enabled: root.editable && !root.masked && root.hasSelection
        onTriggered: root.editor.cut()
    }
    Action {
        text: Strings.text("copy", root.language)
        enabled: !root.masked && root.hasSelection
        onTriggered: root.editor.copy()
    }
    Action {
        text: Strings.text("paste", root.language)
        enabled: root.editable && root.editor.canPaste
        onTriggered: root.editor.paste()
    }
    Action {
        text: Strings.text("deleteSelection", root.language)
        enabled: root.editable && root.hasSelection
        onTriggered: root.editor.remove(root.editor.selectionStart, root.editor.selectionEnd)
    }
    Divider {}
    Action {
        text: Strings.text("selectAll", root.language)
        enabled: root.editor.length > 0
        onTriggered: root.editor.selectAll()
    }
}
