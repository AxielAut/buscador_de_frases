import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Dialogs
import QtQuick.Layouts

ApplicationWindow {
    id: win
    required property var backend
    property bool indexando: false
    property int total: backend.total()

    width: 400
    height: 760
    minimumWidth: 320
    visible: true
    title: qsTr("Buscador de Documentos")
    Material.theme: Material.Light
    Material.accent: "#0d47a1"

    function buscar() {
        const r = backend.buscar(campo.text)
        lista.model = r.docs
        estado.text = r.error !== "" ? r.error : qsTr("%1 documentos encontrados").arg(r.docs.length)
    }

    header: ToolBar {
        Material.background: "#132a55"
        Material.foreground: "white"
        RowLayout {
            anchors.fill: parent
            Label {
                text: win.title
                font.pixelSize: 18
                Layout.fillWidth: true
                Layout.leftMargin: 16
            }
            ToolButton {
                text: "?"
                font.pixelSize: 20
                Accessible.name: qsTr("Ayuda")
                onClicked: ayuda.open()
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12

        TextField {
            id: campo
            placeholderText: qsTr("informe AND (ventas OR factur*)")
            Layout.fillWidth: true
            onAccepted: win.buscar()
        }
        Button {
            text: qsTr("Buscar")
            highlighted: true
            Layout.fillWidth: true
            onClicked: win.buscar()
        }
        Button {
            text: qsTr("Agregar archivos…")
            enabled: !win.indexando
            Layout.fillWidth: true
            onClicked: dlgArchivos.open()
        }
        Button {
            text: qsTr("Agregar carpeta…")
            enabled: !win.indexando
            Layout.fillWidth: true
            onClicked: dlgCarpeta.open()
        }
        ProgressBar {
            id: barra
            visible: win.indexando
            Layout.fillWidth: true
        }
        Button {
            text: qsTr("Cancelar indexación")
            visible: win.indexando
            flat: true
            onClicked: win.backend.cancelar()
        }
        Label {
            id: estado
            text: qsTr("%1 documentos indexados").arg(win.total)
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        ListView {
            id: lista
            clip: true
            spacing: 6
            Layout.fillWidth: true
            Layout.fillHeight: true
            delegate: Resultado {
                width: ListView.view.width
                backend: win.backend
            }
        }
    }

    FileDialog {
        id: dlgArchivos
        fileMode: FileDialog.OpenFiles
        nameFilters: [qsTr("Documentos (*.pdf *.docx *.txt)")]
        onAccepted: {
            win.indexando = true
            win.backend.indexarArchivos(selectedFiles.map(u => u.toString()))
        }
    }
    FolderDialog {
        id: dlgCarpeta
        onAccepted: {
            win.indexando = true
            win.backend.indexarCarpeta(selectedFolder.toString())
        }
    }
    Ayuda {
        id: ayuda
        anchors.centerIn: parent
        width: win.width - 32
    }
    Connections {
        target: win.backend
        function onProgreso(actual: int, n: int, nombre: string) {
            barra.to = n
            barra.value = actual
            estado.text = qsTr("Indexando %1 de %2: %3").arg(actual).arg(n).arg(nombre)
        }
        function onTerminado(resumen: string) {
            win.indexando = false
            win.total = win.backend.total()
            estado.text = resumen
        }
    }
}
