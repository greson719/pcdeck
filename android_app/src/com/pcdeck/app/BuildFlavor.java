package com.pcdeck.app;

/**
 * Compile-time distribution flavor flag.
 * Set to true automatically during Play Store (.aab) packaging and false for direct APK builds.
 */
final class BuildFlavor {
    static final boolean IS_PLAY_STORE_BUILD = false;

    private BuildFlavor() {}
}
