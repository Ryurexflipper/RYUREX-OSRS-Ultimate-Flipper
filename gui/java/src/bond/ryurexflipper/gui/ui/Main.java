package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.Log;
import bond.ryurexflipper.gui.core.SiteTheme;
import bond.ryurexflipper.gui.core.Store;
import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.Locale;
import javax.swing.JOptionPane;
import javax.swing.SwingUtilities;

public final class Main {
    static final String TITLE = "Ryurexflipper";
    static final String VERSION = "0.5.9";

    /** Held until the program ends; the system releases it even after a crash. */
    private static FileLock lock;
    private static volatile App app;

    private Main() {}

    public static void main(String[] args) {
        Locale.setDefault(Locale.US);  // one way of writing numbers everywhere: 1,234.5
        boolean dialogs = args.length == 2 && args[0].equals("--shot-dialogs");
        boolean themes = args.length == 2 && args[0].equals("--shot-themes");
        Path shots = dialogs || themes || args.length == 2 && args[0].equals("--shot") ? Path.of(args[1]) : null;
        Log.init(AppFiles.logs());
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            Log.error("Uncaught error in " + thread.getName(), error);
            SwingUtilities.invokeLater(() -> {
                if (app != null) {
                    app.messages.error("Something went wrong: " + App.reason(error) + ". Details are in the log.");
                }
            });
        });
        if (shots == null && !lockInstance()) {
            JOptionPane.showMessageDialog(null, TITLE + " is already running.", TITLE, JOptionPane.INFORMATION_MESSAGE);
            System.exit(0);
        }
        SwingUtilities.invokeLater(() -> start(shots, dialogs, themes));
    }

    private static void start(Path shots, boolean dialogs, boolean themes) {
        try {
            ClosingFlash.prevent();
            boolean firstStart = !Files.exists(AppFiles.config().resolve("settings.json"));
            Store store = new Store(AppFiles.config());
            Theme.apply(store.get().theme(), SiteTheme.saved(AppFiles.config()));
            App built = new App(store, shots != null);
            AppWindow window = new AppWindow(built, () -> {
                store.flush();
                System.exit(0);
            });
            app = built;
            built.loadAccount();
            if (shots != null) {  // test pictures leave the history archive alone
                (dialogs ? new DialogShots(built, window, shots) : new Shot(built, window, shots, themes)).start();
                return;
            }
            Runtime.getRuntime().addShutdownHook(new Thread(() -> {
                store.flush();
                built.sizes.flush();
            }));
            if (!store.startupWarning().isEmpty()) {
                built.messages.error(store.startupWarning());
            }
            window.open();
            built.history.start();
            if (firstStart && built.settings().favorites().isEmpty() && built.settings().blocked().isEmpty()
                    && Files.isRegularFile(AppFiles.pythonConfig())) {
                window.settings.importFromPython(true);
            }
        } catch (Throwable e) {  // without a window there is nowhere else to say it
            Log.error("Could not start", e);
            if (shots == null) {
                JOptionPane.showMessageDialog(null, "Could not start: " + App.reason(e), TITLE, JOptionPane.ERROR_MESSAGE);
            } else {
                e.printStackTrace();
            }
            System.exit(1);
        }
    }

    private static boolean lockInstance() {
        try {
            Files.createDirectories(AppFiles.config());
            FileChannel channel = FileChannel.open(AppFiles.config().resolve("app.lock"),
                    StandardOpenOption.CREATE, StandardOpenOption.WRITE);
            lock = channel.tryLock();
            return lock != null;
        } catch (IOException e) {
            Log.error("No lock file, starting anyway", e);
            return true;
        }
    }
}
