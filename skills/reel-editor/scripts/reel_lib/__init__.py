"""Library code behind reel.py. Each module does one job and has no side effects on import."""

TARGET_W = 1080
TARGET_H = 1920
VERSION = "2.0.0"
ANALYSIS_VERSION = 3  # raise when `prepare` changes what it writes, so old work folders are redone
NOTE_NO_AUDIO = "This clip has no audio track, so nothing was transcribed."
NOTE_NO_SPEECH = "No speech was recognised in this clip."
NOTE_NOISY = (
    "Background sound is close to the level of the voice, so pauses were taken from the "
    "transcript and cut more cautiously."
)
