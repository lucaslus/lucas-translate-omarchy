import QtQuick
import QtQuick.Layouts
import qs.Commons as Commons
import qs.Ui as Ui
import "Model.js" as Model
import "Strings.js" as Strings

Ui.BorderSurface {
    id: root
    objectName: "result." + card.service
    required property var card
    required property var service
    property bool historical: false
    property bool copied: false
    readonly property string failureCode: card.failure ? card.failure.code || "" : ""
    readonly property bool configurationFailure: ["configuration","unauthorized","forbidden"].indexOf(failureCode) >= 0
    readonly property int retrySeconds: card.failure && card.failure.retry_at_ms ? Math.max(0,Math.ceil((card.failure.retry_at_ms - service.now)/1000)) : 0
    onCardChanged: copied = false
    Timer { id: copyReset; interval: 1500; onTriggered: root.copied = false }
    implicitHeight: content.implicitHeight + contentTopInset + contentBottomInset
    padding: Commons.Style.spacing.sm
    radius: Commons.Style.cornerRadius
    color: "transparent"
    borderSpec: Commons.Border.none()

    ColumnLayout {
        id: content
        x: root.contentLeftInset; y: root.contentTopInset
        width: root.width - root.contentLeftInset - root.contentRightInset
        spacing: Commons.Style.spacing.sm
        Ui.PanelSeparator { Layout.fillWidth: true; foreground: Commons.Color.popups.text }
        RowLayout {
            Layout.fillWidth: true
            spacing: Commons.Style.spacing.sm
            ProviderIcon { objectName: "providerIcon." + root.card.service; provider: root.card.service }
            NativeText { text: Model.providerLabel(root.card.service, root.service.language); font.bold: true; Layout.fillWidth: true }
            NativeLoadingIcon { objectName: "loading." + root.card.service; visible: !!root.card.pending; label: root.service.tr("loading") }
            NativeButton { foreground: Commons.Color.popups.text;
                objectName: "retry." + root.card.service
                visible: !!root.card.error && !root.historical
                text: root.configurationFailure ? root.service.tr("settings") : root.retrySeconds ? root.retrySeconds + "s" : root.service.tr("retry")
                focusable: true; enabled: !root.service.busy && !root.retrySeconds
                onClicked: root.configurationFailure ? root.service.settingsRequested() : root.service.translate(root.card.text || root.service.text, root.card.service)
            }
        }
        NativeText {
            visible: !!root.card.error
            text: root.card.failure ? Strings.failure(root.failureCode,root.service.language) : Strings.message(root.card.error || "",root.service.language); color: Commons.Color.urgent; Layout.fillWidth: true
        }
        NativeText {
            visible: !!root.card.dict
            text: root.card.dict ? root.card.dict.word : ""
            font.pixelSize: Commons.Style.font.heading; font.bold: true; Layout.fillWidth: true
        }
        Flow {
            visible: !!root.card.dict
            Layout.fillWidth: true; spacing: Commons.Style.spacing.sm
            Repeater {
                model: root.card.dict ? [
                    {label:root.service.tr("uk"), phonetic:root.card.dict.uk_phonetic, url:root.card.dict.uk_speech},
                    {label:root.service.tr("us"), phonetic:root.card.dict.us_phonetic, url:root.card.dict.us_speech}
                ].filter(function(value) { return !!value.phonetic }) : []
                NativeButton { foreground: Commons.Color.popups.text;
                    required property var modelData
                    text: modelData.label + " /" + modelData.phonetic + "/"
                    focusable: true; enabled: !!modelData.url
                    tooltipText: root.service.tr("pronunciation")
                    onClicked: root.service.request("speak", {url:modelData.url})
                }
            }
        }
        Repeater {
            model: root.card.dict ? root.card.dict.meanings || [] : []
            NativeText {
                required property var modelData
                text: modelData.join(" "); Layout.fillWidth: true
            }
        }
        NativeArea {
            objectName: "resultText." + root.card.service
            visible: !!text && (!root.card.pending || !!root.card.streaming) && !Model.repeatsDictionary(root.card)
            text: Model.translated(root.card)
            readOnly: true
            padding: 0
            background: null
            Layout.fillWidth: true
            implicitHeight: contentHeight
        }
        NativeText {
            objectName: "technicalReview." + root.card.service
            visible: !root.card.pending && !root.card.error && !!root.card.technical_warnings && root.card.technical_warnings.length > 0
            text: visible ? root.service.tr("technicalReview").replace("%1", root.card.technical_warnings.join(" · ")) : ""
            color: Commons.Color.warning
            Layout.fillWidth: true
        }
        Flow {
            visible: !!root.card.dictionary_help
            spacing: Commons.Style.spacing.sm; Layout.fillWidth: true
            Repeater {
                model: root.card.dictionary_help ? root.card.dictionary_help.suggestions || [] : []
                NativeButton { foreground: Commons.Color.popups.text;
                    required property string modelData
                    text: modelData; focusable: true
                    onClicked: root.service.translate(modelData)
                }
            }
        }
        RowLayout {
            visible: !root.card.pending && !root.card.error
            Layout.fillWidth: true
            NativeText {
                text: Strings.languageName(root.card.detected_from, root.service.language) + " → " + Strings.languageName(root.card.detected_to, root.service.language)
                font.pixelSize: Commons.Style.font.caption; secondary: true; elide: Text.ElideRight; Layout.fillWidth: true
            }
            NativeIconButton { objectName: "copy." + root.card.service; name: root.copied ? "check" : "copy"; tooltipText: root.service.tr(root.copied ? "copied" : "copy"); onClicked: root.service.copy(Model.translated(root.card),function(ok) { if (ok) { root.copied = true; copyReset.restart() } }) }
            NativeIconButton { objectName: "favorite." + root.card.service; name: "favorites"; filled: !!root.service.favoriteStates[root.service.favoriteKey(root.card)]; enabled: !root.service.favoritePending[root.service.favoriteKey(root.card)]; tooltipText: root.service.tr(filled ? "remove" : "favorite"); onClicked: root.service.favorite(root.card) }
        }
    }
}
