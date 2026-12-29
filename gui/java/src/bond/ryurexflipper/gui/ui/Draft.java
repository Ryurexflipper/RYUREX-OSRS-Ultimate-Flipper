package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.Settings;
import bond.ryurexflipper.gui.core.Model.World;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/** A changeable copy of the settings, so a change only has to name what it changes. */
final class Draft {
    World world;
    String theme;
    boolean allColumns, autoRefresh;
    int refreshSeconds;
    String activePreset;
    Filters filters;
    final Map<String, Filters> customPresets;
    final List<Integer> favorites;
    final List<Item> blocked;
    List<Alert> alerts;
    int windowWidth, windowHeight, dividerLocation, uiScale;

    private Draft(Settings s) {
        world = s.world();
        theme = s.theme();
        allColumns = s.allColumns();
        autoRefresh = s.autoRefresh();
        refreshSeconds = s.refreshSeconds();
        activePreset = s.activePreset();
        filters = s.filters();
        customPresets = new LinkedHashMap<>(s.customPresets());
        favorites = new ArrayList<>(s.favorites());
        blocked = new ArrayList<>(s.blocked());
        alerts = new ArrayList<>(s.alerts());
        windowWidth = s.windowWidth();
        windowHeight = s.windowHeight();
        dividerLocation = s.dividerLocation();
        uiScale = s.uiScale();
    }

    static Settings change(Settings s, Consumer<Draft> edit) {
        Draft d = new Draft(s);
        edit.accept(d);
        return new Settings(d.world, d.theme, d.allColumns, d.autoRefresh, d.refreshSeconds, d.activePreset, d.filters,
                d.customPresets, d.favorites, d.blocked, d.alerts, d.windowWidth, d.windowHeight, d.dividerLocation,
                d.uiScale);
    }
}
