import cv2
import os
import shutil
import time
import re
import sys

import pygame  # audio playback

# -----------------------------
# Config
# -----------------------------
VIDEO_PATH = r"C:\Users\shoun\Music\ascii video\Video Project.mp4"
AUDIO_PATH = r"C:\Users\shoun\Music\ascii video\music.mp3"
LRC_PATH   = r"C:\Users\shoun\Music\ascii video\lyrics.lrc"

# Dot-style "pixels" from darkest -> brightest
ASCII_CHARS = "  .oO"   # space, ., small dot, big dot

# -----------------------------
# Lyrics handling
# -----------------------------
TIME_TAG_RE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")

def load_lyrics(lrc_path):
    """
    Parse .lrc file into a list of (time_in_seconds, text)
    """
    if not os.path.exists(lrc_path):
        print(f"[WARN] Lyrics file not found: {lrc_path}")
        return []

    lyrics = []
    with open(lrc_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            matches = TIME_TAG_RE.findall(line)
            if not matches:
                continue
            # Remove all [mm:ss.xx] tags from the line to get pure text
            text = TIME_TAG_RE.sub("", line).strip()
            if not text:
                continue
            for mm, ss in matches:
                t = int(mm) * 60 + float(ss)
                lyrics.append((t, text))
    lyrics.sort(key=lambda x: x[0])
    return lyrics

def get_current_lyric(lyrics, current_time):
    """
    Given current playback time in seconds, find the active lyric line.
    """
    if not lyrics:
        return ""
    current_line = ""
    for t, text in lyrics:
        if current_time >= t:
            current_line = text
        else:
            break
    return current_line

# -----------------------------
# Coloring helpers
# -----------------------------
def colorize_ascii_char(char, value):
    """
    Color a single ASCII "pixel" based on brightness value (0-255).
    Uses ANSI escape codes (works in Windows Terminal / modern consoles).
    """
    if value < 40:
        return f"\033[90m{char}\033[0m"       # very dark -> dark gray
    elif value < 100:
        return f"\033[37m{char}\033[0m"       # mid -> white
    elif value < 180:
        return f"\033[97m{char}\033[0m"       # bright -> bright white
    else:
        return f"\033[1;97m{char}\033[0m"     # very bright -> bold bright white

def colorize_lyric_line(text):
    """
    Color the whole lyric line in bold yellow.
    """
    return f"\033[1;93m{text}\033[0m"

# -----------------------------
# ASCII conversion
# -----------------------------
def frame_to_ascii(frame, width, height):
    """
    Convert a BGR frame to colored dot-style ASCII art
    with given width and height (in characters).
    """
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    # Increase contrast / visibility
    gray = cv2.equalizeHist(gray)

    # Use full height (no vertical squish) to make it bigger
    aspect_ratio = 1.0
    new_height = int(height * aspect_ratio)
    if new_height < 1:
        new_height = 1

    resized = cv2.resize(gray, (width, new_height), interpolation=cv2.INTER_AREA)

    ascii_lines = []
    scale = len(ASCII_CHARS) / 256.0

    for y in range(resized.shape[0]):
        row = resized[y]
        line_chars = []
        for pixel in row:
            idx = int(pixel * scale)
            if idx >= len(ASCII_CHARS):
                idx = len(ASCII_CHARS) - 1
            ch = ASCII_CHARS[idx]
            colored_ch = colorize_ascii_char(ch, pixel)
            line_chars.append(colored_ch)
        ascii_lines.append("".join(line_chars))

    # If we resized to fewer lines than height, pad with empty lines
    empty_line = " " * width
    while len(ascii_lines) < height:
        ascii_lines.append(empty_line)

    return ascii_lines[:height]

def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")

# -----------------------------
# Main playback
# -----------------------------
def main():
    # -----------------
    # Open video
    # -----------------
    print("[INFO] Trying to open video...")
    print("       Path:   ", VIDEO_PATH)
    print("       Exists?:", os.path.exists(VIDEO_PATH))

    cap = cv2.VideoCapture(VIDEO_PATH)
    if not cap.isOpened():
        print(f"[ERROR] Could not open video: {VIDEO_PATH}")
        print("        - Check the path")
        print("        - Check that the file name matches exactly")
        print("        - If needed, convert the video to MP4 (H.264)")
        sys.exit(1)

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0 or fps > 240:
        fps = 25.0  # fallback if FPS not reported correctly
    frame_duration = 1.0 / fps

    # -----------------
    # Terminal size
    # -----------------
    term_size = shutil.get_terminal_size()
    term_width, term_height = term_size.columns, term_size.lines

    # Fill almost the whole screen
    ascii_height = max(5, term_height - 2)
    ascii_width = max(20, term_width)

    # -----------------
    # Load lyrics
    # -----------------
    lyrics = load_lyrics(LRC_PATH)

    # -----------------
    # Init pygame audio
    # -----------------
    try:
        pygame.mixer.init()
    except Exception as e:
        print("Error initializing audio (pygame.mixer):", e)
        print("Continuing without audio...")
        pygame.mixer = None

    # Load and start song
    if pygame.mixer and os.path.exists(AUDIO_PATH):
        try:
            pygame.mixer.music.load(AUDIO_PATH)
            start_time = time.time()
            pygame.mixer.music.play()
        except Exception as e:
            print("Error loading/playing audio:", e)
            start_time = time.time()
    else:
        if not os.path.exists(AUDIO_PATH):
            print(f"[WARN] Audio file not found: {AUDIO_PATH}")
        start_time = time.time()

    # -----------------
    # Playback loop
    # -----------------
    frame_index = 0

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break  # video ended

            # Target time for this frame
            target_time = frame_index * frame_duration
            now = time.time()
            elapsed = now - start_time
            delay = target_time - elapsed
            if delay > 0:
                time.sleep(delay)
                now = time.time()
                elapsed = now - start_time

            # Convert frame to colored dot ASCII
            ascii_lines = frame_to_ascii(frame, ascii_width, ascii_height)

            # Get and overlay lyric line NEAR THE BOTTOM
            current_lyric = get_current_lyric(lyrics, elapsed)
            if current_lyric:
                bottom_row = max(len(ascii_lines) - 2, 0)   # second line from bottom
                visible_width = ascii_width
                lyric_text = current_lyric

                # Truncate if too long for width
                if len(lyric_text) > visible_width:
                    lyric_text = lyric_text[:visible_width]

                padding = max((visible_width - len(lyric_text)) // 2, 0)
                raw_line = (" " * padding) + lyric_text
                raw_line = raw_line[:visible_width].ljust(visible_width)

                colored_line = colorize_lyric_line(raw_line)
                ascii_lines[bottom_row] = colored_line

            # Draw on screen
            clear_screen()
            print("\n".join(ascii_lines))

            frame_index += 1

            # Optional: stop if audio has finished (if mixer is available)
            if pygame.mixer and not pygame.mixer.music.get_busy():
                break

    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        if pygame.mixer:
            pygame.mixer.music.stop()
            pygame.mixer.quit()
        clear_screen()
        print("Playback finished.")

if __name__ == "__main__":
    main()
