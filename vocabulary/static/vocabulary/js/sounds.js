(() => {
    "use strict";

    const soundSources = {
        click: "/static/vocabulary/sounds/click.mp3",
        victory: "/static/vocabulary/sounds/victory.mp3",
        correct: "/static/vocabulary/sounds/correct_feedback.mp3",
        quietCorrect: "/static/vocabulary/sounds/correct_quiet.mp3",
        wrong: "/static/vocabulary/sounds/wrong.mp3",
        letterAdd: "/static/vocabulary/sounds/letter_add.mp3",
        letterRemove: "/static/vocabulary/sounds/letter_remove.mp3",
    };

    const soundVolumes = {
        click: 0.30,
        victory: 0.45,
        correct: 1.0,
        quietCorrect: 1.0,
        wrong: 0.35,
        letterAdd: 0.25,
        letterRemove: 0.20,
    };

    const AudioContextClass =
        window.AudioContext ||
        window.webkitAudioContext;

    let audioContext = null;

    const buffers = {};
    const downloads = {};
    const fallbackPools = {};
    const fallbackIndexes = {};

    // Preload the original sound files.
    if (AudioContextClass) {
        Object.entries(soundSources).forEach(([name, url]) => {
            downloads[name] = fetch(url)
                .then(response => {
                    if (!response.ok) {
                        throw new Error("HTTP " + response.status);
                    }
                    return response.arrayBuffer();
                })
                .catch(error => {
                    console.warn("[Gradivo Audio] Load failed:", name, error);
                    return null;
                });
        });
    }


    let clockSample = null;
    let nonRunningSince = null;
    let lastRecoveryAt = 0;

    const pendingResumes = new WeakSet();

    function createAudioContext(reason) {
        const previous = audioContext;

        audioContext = null;
        clockSample = null;
        nonRunningSince = null;

        if (previous && previous.state !== "closed") {
            previous.close().catch(() => {});
        }

        audioContext = new AudioContextClass();

        lastRecoveryAt = performance.now();

        const context = audioContext;

        console.info("[Gradivo Audio] Context created:", reason);

        Object.keys(downloads).forEach(async name => {
            if (buffers[name]) return;

            try {
                const data = await downloads[name];

                if (data) {
                    buffers[name] =
                        await context.decodeAudioData(data.slice(0));
                }
            } catch (error) {
                console.warn("[Gradivo Audio] Decode failed:", name, error);
            }
        });

        return context;
    }

    function isAudioClockStalled(context, now) {
        if (context.state !== "running") {
            clockSample = null;
            return false;
        }

        const current = context.currentTime;

        if (
            !clockSample ||
            clockSample.context !== context ||
            current > clockSample.time + 0.001
        ) {
            clockSample = {
                context: context,
                time: current,
                observedAt: now
            };

            return false;
        }

        return now - clockSample.observedAt > 700;
    }

    function unlockAudio(event) {
        if (!event.isTrusted || !AudioContextClass) return;

        try {
            const now = performance.now();

            if (!audioContext || audioContext.state === "closed") {
                createAudioContext("initial activation");
            }

            let context = audioContext;

            if (context.state === "running") {
                nonRunningSince = null;
            } else if (nonRunningSince === null) {
                nonRunningSince = now;
            }

            const stalled = isAudioClockStalled(context, now);

            const interruptedTooLong =
                nonRunningSince !== null &&
                now - nonRunningSince > 1500;

            if (
                (stalled || interruptedTooLong) &&
                now - lastRecoveryAt > 1500
            ) {
                context = createAudioContext(
                    stalled ? "stalled clock" : "interrupted audio"
                );
            }

            if (
                context.state !== "running" &&
                !pendingResumes.has(context)
            ) {
                pendingResumes.add(context);

                context.resume()
                    .catch(error => {
                        console.warn(
                            "[Gradivo Audio] Resume failed:", error
                        );
                    })
                    .finally(() => {
                        pendingResumes.delete(context);
                    });
            }

        } catch (error) {
            console.warn("[Gradivo Audio] Recovery failed:", error);
        }
    }

    ["pointerup", "touchend", "click", "keydown"].forEach(eventName => {
        document.addEventListener(eventName, unlockAudio, {
            capture: true,
            passive: true
        });
    });

    // Play a decoded sound using Web Audio.
    function playBufferedSound(name) {
        if (!audioContext ||
            audioContext.state !== "running" ||
            !buffers[name]) {
            return false;
        }

        try {
            const source = audioContext.createBufferSource();
            const gain = audioContext.createGain();

            source.buffer = buffers[name];
            gain.gain.value = soundVolumes[name] ?? 0.3;

            source.connect(gain);
            gain.connect(audioContext.destination);

            source.onended = () => {
                source.disconnect();
                gain.disconnect();
            };

            source.start(0);

            return true;
        } catch (error) {
            console.warn("[Gradivo Audio] Web Audio failed:", error);
            return false;
        }
    }

    // Fallback for older browsers or sounds still loading.
    function playFallback(name) {
        if (!fallbackPools[name]) {
            fallbackPools[name] = [];
            fallbackIndexes[name] = 0;
        }

        const index = fallbackIndexes[name];

        if (!fallbackPools[name][index]) {
            fallbackPools[name][index] =
                new Audio(soundSources[name]);
        }

        const audio = fallbackPools[name][index];

        fallbackIndexes[name] = (index + 1) % 4;

        try {
            audio.volume = soundVolumes[name] ?? 0.3;

            audio.pause();
            audio.currentTime = 0;

            const result = audio.play();

            if (result && typeof result.catch === "function") {
                result.catch(error => {
                    console.warn(
                        "[Gradivo Audio] Playback failed:",
                        name,
                        error.name,
                        error.message
                    );
                });
            }
        } catch (error) {
            console.warn("[Gradivo Audio] Fallback failed:", error);
        }
    }

    // Preserve the existing interface used by all lessons.
    window.playSound = function(name) {
        if (!soundSources[name]) return;

        if (!playBufferedSound(name)) {
            playFallback(name);
        }
    };
})();
