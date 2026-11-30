"""Global audio manager for music and sound effects."""
import os

import pygame


BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_asset(path):
    """Resolve asset paths reliably regardless of current working directory."""
    if os.path.isabs(path):
        return path
    return os.path.join(BASE_DIR, path)


class AudioManager:
    """Manages background music and sound effects across launcher and game."""

    SOUND_FILES = {
        "sfx_arrow": "data/sfx_arrow.wav",
        "sfx_cannon": "data/sfx_cannon.wav",
        "sfx_ice": "data/sfx_ice.wav",
        "sfx_laser": "data/sfx_laser.wav",
        "sfx_death": "data/sfx_death.wav",
        "sfx_skeleton": "data/sfx_death.wav",
        "sfx_demon": "data/sfx_fire.wav",
        "sfx_fire": "data/sfx_fire.wav",
        "sfx_dreadlord": "data/sfx_finalboss.mp3",
        "sfx_finalboss": "data/sfx_finalboss.mp3",
        "sfx_walk_skeleton": "data/sfx_walk_skeleton.wav",
        "sfx_walk_demon": "data/sfx_fire.wav",
        "sfx_walk_dreadlord": "data/sfx_finalboss.mp3",
        "sfx_hit": "data/sfx_arrow.wav",
    }

    def __init__(self, music_volume=0.5, sfx_volume=0.7, is_muted=False):
        self.music_volume = float(music_volume)
        self.sfx_volume = float(sfx_volume)
        self.is_muted = bool(is_muted)
        self._saved_volume = self.music_volume if self.music_volume > 0 else 0.5
        self.current_track = None
        self.sounds = {}
        self.cooldowns = {}
        if self._ensure_mixer():
            self._preload_default_sounds()

    def _ensure_mixer(self):
        """Initialize pygame.mixer if it isn't already running."""
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            return bool(pygame.mixer.get_init())
        except pygame.error:
            return False

    def _preload_default_sounds(self):
        """Load each sound file independently so one missing file never blocks others."""
        cache = {}
        for name, rel_path in self.SOUND_FILES.items():
            abs_path = _resolve_asset(rel_path)
            if not os.path.exists(abs_path):
                continue
            try:
                if abs_path not in cache:
                    snd = pygame.mixer.Sound(abs_path)
                    snd.set_volume(0.0 if self.is_muted else self.sfx_volume)
                    cache[abs_path] = snd
                self.sounds[name] = cache[abs_path]
            except (pygame.error, OSError):
                continue

    def _apply_sfx_volume(self):
        vol = 0.0 if self.is_muted else self.sfx_volume
        for snd in set(self.sounds.values()):
            try:
                snd.set_volume(vol)
            except pygame.error:
                pass

    def play_music(self, track_path, loop=True, fade_ms=500):
        """Stop and unload any previous track, then load and play the new track."""
        if not self._ensure_mixer():
            return
        resolved = _resolve_asset(track_path)
        pygame.mixer.music.stop()
        try:
            pygame.mixer.music.unload()
        except pygame.error:
            pass
        try:
            pygame.mixer.music.load(resolved)
            pygame.mixer.music.set_volume(0.0 if self.is_muted else self.music_volume)
            pygame.mixer.music.play(loops=-1 if loop else 0, fade_ms=max(0, int(fade_ms)))
            self.current_track = resolved
        except (pygame.error, FileNotFoundError, OSError):
            self.current_track = None

    def toggle_mute(self):
        """Toggle mute state for both music and sound effects."""
        if not self.is_muted:
            if self._ensure_mixer():
                vol = pygame.mixer.music.get_volume()
                if vol > 0.0:
                    self._saved_volume = vol
                pygame.mixer.music.set_volume(0.0)
            self.is_muted = True
        else:
            restore = self._saved_volume if self._saved_volume > 0.0 else 0.5
            if self._ensure_mixer():
                pygame.mixer.music.set_volume(restore)
            self.music_volume = restore
            self.is_muted = False
        self._apply_sfx_volume()
        return self.is_muted

    def set_volume(self, value):
        """Set music volume between 0.0 and 1.0."""
        value = round(max(0.0, min(1.0, float(value))), 2)
        if self._ensure_mixer():
            pygame.mixer.music.set_volume(value)
        self.music_volume = value
        self.is_muted = (value == 0.0)
        if value > 0.0:
            self._saved_volume = value
        self._apply_sfx_volume()

    def stop_music(self, fade_ms=1000):
        """Fade out or stop the currently playing music track."""
        if self._ensure_mixer() and pygame.mixer.music.get_busy():
            if fade_ms > 0:
                pygame.mixer.music.fadeout(fade_ms)
            else:
                pygame.mixer.music.stop()
        self.current_track = None

    def load_sound(self, name, path):
        """Preload a sound effect for later playback."""
        resolved = _resolve_asset(path)
        if not self._ensure_mixer() or not os.path.exists(resolved):
            return None
        try:
            sound = pygame.mixer.Sound(resolved)
            sound.set_volume(0.0 if self.is_muted else self.sfx_volume)
            self.sounds[name] = sound
            return sound
        except (pygame.error, OSError):
            return None

    def play_sound(self, name, cooldown_ms=0, volume_scale=1.0):
        """Play a preloaded sound effect by name with an optional cooldown."""
        if self.is_muted:
            return
        if not self.sounds and self._ensure_mixer():
            self._preload_default_sounds()
        sound = self.sounds.get(name)
        if sound is not None and self._ensure_mixer():
            now = pygame.time.get_ticks()
            if cooldown_ms > 0:
                last = self.cooldowns.get(name)
                if last is not None and now - last < cooldown_ms:
                    return
            self.cooldowns[name] = now
            try:
                sound.set_volume(max(0.0, min(1.0, self.sfx_volume * volume_scale)))
                sound.play()
            except pygame.error:
                pass
