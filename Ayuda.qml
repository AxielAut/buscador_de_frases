import QtQuick
import QtQuick.Controls

Dialog {
    title: qsTr("Sintaxis de búsqueda")
    modal: true
    standardButtons: Dialog.Close

    Label {
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.StyledText
        text: qsTr("<b>ventas informe</b>: ambas palabras<br><br>"
            + "<b>ventas AND informe</b>: ambas (también &amp;&amp;)<br><br>"
            + "<b>ventas OR facturación</b>: cualquiera (también ||)<br><br>"
            + "<b>informe NOT borrador</b>: excluye (también -borrador)<br><br>"
            + "<b>\"informe mensual\"</b>: frase exacta<br><br>"
            + "<b>\"informe ventas\"~5</b>: palabras cercanas, con 5 o menos entre ellas<br><br>"
            + "<b>factur*</b>: palabras que empiezan así<br><br>"
            + "<b>informe AND (ventas OR compras)</b>: agrupar<br><br>"
            + "Los operadores van en MAYÚSCULAS. Se ignoran tildes y mayúsculas en las palabras.")
    }
}
