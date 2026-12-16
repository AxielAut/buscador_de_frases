import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: tarjeta
    required property var modelData
    required property var backend
    property bool abierto: false
    property var partes: []

    height: col.implicitHeight + 16
    radius: 8
    color: abierto ? "#eaf2fd" : "white"
    border.color: "#d5dbe5"

    ColumnLayout {
        id: col
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 8

        Label {
            text: tarjeta.modelData.nombre
            textFormat: Text.PlainText
            font.bold: true
            wrapMode: Text.WrapAnywhere
            Layout.fillWidth: true
        }
        Label {
            text: "%1 · %2 · %3".arg(tarjeta.modelData.tipo).arg(tarjeta.modelData.tam).arg(tarjeta.modelData.carpeta)
            textFormat: Text.PlainText
            elide: Text.ElideMiddle
            opacity: 0.7
            Layout.fillWidth: true
        }
        RowLayout {
            Button {
                text: tarjeta.abierto ? qsTr("Ocultar") : qsTr("Ver fragmentos")
                flat: true
                onClicked: {
                    if (!tarjeta.abierto)
                        tarjeta.partes = tarjeta.backend.fragmentos(tarjeta.modelData.id)
                    tarjeta.abierto = !tarjeta.abierto
                }
            }
            Button {
                text: qsTr("Abrir")
                onClicked: {
                    if (!tarjeta.backend.abrir(tarjeta.modelData.ruta))
                        text = qsTr("No se pudo abrir")
                }
            }
        }
        Repeater {
            model: tarjeta.abierto ? tarjeta.partes : []
            delegate: Label {
                required property var modelData
                text: "<b>" + modelData.loc + "</b><br>" + modelData.texto
                textFormat: Text.RichText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
                bottomPadding: 6
            }
        }
    }
}
