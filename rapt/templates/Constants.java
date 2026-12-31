package org.renpy.android;

public class Constants {
    // Used by the in-app purchasing code.
    public static String store = "{{ config.store }}";

// The names of the asset packs to check and download.
    public static String assetPacks[ ] = { {% for pack in asset_pack_names %}"{{ pack }}"{% if not loop.last %}, {% endif %}{% endfor %} };

    // Installed APK packages that provide additional game RPAs.
    public static String[] rpaExtensionPackages = { };

}
