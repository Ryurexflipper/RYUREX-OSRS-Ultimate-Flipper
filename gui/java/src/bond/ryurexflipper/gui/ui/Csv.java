package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.Flip;
import java.awt.Component;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Collectors;
import javax.swing.JFileChooser;
import javax.swing.JOptionPane;
import javax.swing.SwingUtilities;
import javax.swing.filechooser.FileNameExtensionFilter;

/** The table as shown, written as a CSV file. */
final class Csv {
    private Csv() {}

    static void export(App app, Component parent, DataTable<Flip> table) {
        JFileChooser chooser = new JFileChooser();
        chooser.setSelectedFile(new File("flips.csv"));
        chooser.setFileFilter(new FileNameExtensionFilter("CSV files", "csv"));
        if (chooser.showSaveDialog(SwingUtilities.getWindowAncestor(parent)) != JFileChooser.APPROVE_OPTION) {
            return;
        }
        File chosen = chooser.getSelectedFile();
        File file = chosen.getName().toLowerCase(java.util.Locale.ROOT).endsWith(".csv") ? chosen : new File(chosen.getPath() + ".csv");
        if (file.exists() && JOptionPane.showConfirmDialog(SwingUtilities.getWindowAncestor(parent), "Replace " + file.getName() + "?",
                "Export CSV", JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION) {
            return;
        }
        List<DataTable.Column<Flip>> columns = table.visibleColumns();
        List<String> lines = new ArrayList<>();
        lines.add(columns.stream().map(c -> cell(c.title())).collect(Collectors.joining(",")));
        for (Flip f : table.viewRows()) {
            lines.add(columns.stream().map(c -> cell(value(c, f))).collect(Collectors.joining(",")));
        }
        app.background(() -> Files.writeString(file.toPath(), "\uFEFF" + String.join("\r\n", lines) + "\r\n", StandardCharsets.UTF_8),
                done -> app.messages.post("Exported " + (lines.size() - 1) + " flips to " + file),
                error -> app.messages.error("Export failed: " + App.reason(error)));
    }

    /** Numbers go out bare so a spreadsheet can add them up. Text is made safe, so it cannot run as a formula. */
    private static String value(DataTable.Column<Flip> column, Flip f) {
        if (column.kind() == DataTable.Kind.NUMBER) {
            return column.value().apply(f) instanceof Number n ? n.toString() : column.text().apply(f);
        }
        String text = column.text().apply(f).replace("▲ ", "").replace("▼ ", "");
        if (text.equals("-")) {
            return "";
        }
        return !text.isEmpty() && "=+-@\t\r".indexOf(text.charAt(0)) >= 0 ? "'" + text : text;
    }

    private static String cell(String text) {
        return "\"" + text.replace("\"", "\"\"") + "\"";
    }
}
