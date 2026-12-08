import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import qs.Commons as Commons
import "Strings.js" as Strings

ColumnLayout {
    id: root
    objectName: "glossarySettings"
    required property var service
    property int count: -1
    property bool updating: false
    property bool confirmClear: false
    property int revision: 0
    spacing: Commons.Style.space(4)

    function tr(key) { return service ? service.tr(key) : Strings.text(key, "en") }
    function refresh() {
        if (!service || !service.ready || !visible || updating) return
        var current = revision
        service.request("glossary.status", {}, function(ok, data) {
            if (ok && current === root.revision) root.count = data.count
        })
    }
    function importFile(url) { update("glossary.import", {url:String(url)}) }
    function update(method, params) {
        if (!service || !service.ready || updating) return
        updating = true; revision++
        service.error = ""; service.notice = ""
        service.request(method, params, function(ok, data) {
            root.updating = false
            if (ok) {
                root.count = data.count
                root.confirmClear = false
                root.service.notice = root.tr(method === "glossary.import" ? "glossaryImported" : "glossaryCleared")
            }
        })
    }
    onVisibleChanged: {
        if (visible) refresh()
        else {
            confirmClear = false
            if (picker.visible) picker.close()
        }
    }
    Component.onCompleted: refresh()
    Connections { target: root.service; function onReadyChanged() { root.refresh() } }

    FileDialog {
        id: picker
        objectName: "glossaryFileDialog"
        title: root.tr("importGlossary")
        options: FileDialog.DontUseNativeDialog | FileDialog.ReadOnly
        // The translation layer window keeps exclusive keyboard focus.
        popupType: Controls.Popup.Item
        nameFilters: [root.tr("csvFiles")]
        onAccepted: root.importFile(selectedFile)
    }

    NativeSectionHeader { text: root.tr("glossary"); Layout.fillWidth: true }
    NativeText { text: root.tr("glossaryHelp"); secondary: true; Layout.fillWidth: true }
    NativeText {
        visible: root.count >= 0
        text: Strings.glossaryCount(root.count, root.service ? root.service.language : "en")
        secondary: true
        Layout.fillWidth: true
    }
    RowLayout {
        Layout.fillWidth: true
        enabled: !!root.service && root.service.ready && !root.updating
        NativeButton {
            objectName: "glossary.import"
            text: root.tr("importGlossary"); focusable: true
            visible: !root.confirmClear
            onClicked: picker.open()
        }
        NativeButton {
            objectName: "glossary.clear"
            text: root.tr(root.confirmClear ? "confirmGlossaryClear" : "clearGlossary")
            focusable: true; visible: root.count > 0
            onClicked: {
                if (root.confirmClear) root.update("glossary.clear", {})
                else root.confirmClear = true
            }
        }
        NativeButton {
            text: root.tr("cancel"); focusable: true; visible: root.confirmClear
            onClicked: root.confirmClear = false
        }
    }
}
