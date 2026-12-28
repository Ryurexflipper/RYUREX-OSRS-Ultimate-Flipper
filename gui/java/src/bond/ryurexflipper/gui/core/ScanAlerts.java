package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.Scans.Alert;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Remembers which dips and dumps were told already, so that one stays quiet for half an hour and while it lasts. */
public final class ScanAlerts {
    private static final long QUIET = 30 * 60;

    private record Key(World world, Scans.Kind kind, int id) {}

    // Guarded by this. Both only hold what a scan or the last half hour put in them.
    private final Map<World, Set<Key>> previous = new HashMap<>();
    private final Map<Key, Long> told = new HashMap<>();

    /** The alerts that are new. Call it after every scan, with an empty list too. */
    public synchronized List<Alert> fresh(World world, List<Alert> now, long nowSeconds) {
        told.values().removeIf(at -> nowSeconds - at >= QUIET);
        Set<Key> before = previous.getOrDefault(world, Set.of()), current = new HashSet<>();
        List<Alert> found = new ArrayList<>();
        for (Alert alert : now) {
            Key key = new Key(world, alert.kind(), alert.id());
            if (current.add(key) && !before.contains(key) && told.putIfAbsent(key, nowSeconds) == null) {
                found.add(alert);
            }
        }
        previous.put(world, current);
        return List.copyOf(found);
    }
}
