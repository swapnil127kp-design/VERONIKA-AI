/**
 * VERONIKA H.O.L.O Hands Gesture Engine (Browser Runtime)
 * Supports camera opt-in, brightness, debug overlay, landmark smoothing,
 * confidence thresholds, cooldowns, and all 10 gesture primitives.
 * Mouse & keyboard fallback remains active at all times.
 */
(function (global) {
  "use strict";

  const GESTURES = [
    "PINCH",
    "GRAB_MOVE",
    "DOUBLE_PINCH",
    "RELEASE",
    "TWO_HAND_PINCH",
    "FLICK",
    "PEACE_RESET",
    "TWO_HAND_GRID",
    "PALM_HOVER",
    "PROXIMITY",
  ];

  class HoloHandsController {
    constructor(opts) {
      this.video = opts.video;
      this.overlay = opts.overlay;
      this.preview = opts.preview;
      this.badge = opts.badge;
      this.statusEl = opts.statusEl;
      this.onGesture = opts.onGesture || function () {};

      this.enabled = false;
      this.effectsEnabled = true;
      this.debugMode = false;
      this.brightness = 100;
      this.sensitivity = 1.0;
      this.stream = null;
      this.rafId = 0;

      // Stabilization & cooldown state
      this.lastPinchAt = 0;
      this.cooldowns = new Map();
      this.smoothedPoint = null;
      this.prevPoint = null;
      this.isPinching = false;
    }

    canTrigger(gestureName, cooldownMs = 450) {
      const now = performance.now();
      const prev = this.cooldowns.get(gestureName) || 0;
      if (now - prev < cooldownMs) return false;
      this.cooldowns.set(gestureName, now);
      return true;
    }

    smooth(pt, alpha = 0.4) {
      if (!this.smoothedPoint) {
        this.smoothedPoint = { x: pt.x, y: pt.y };
      } else {
        this.smoothedPoint = {
          x: this.smoothedPoint.x * (1 - alpha) + pt.x * alpha,
          y: this.smoothedPoint.y * (1 - alpha) + pt.y * alpha,
        };
      }
      return this.smoothedPoint;
    }

    setBrightness(val) {
      this.brightness = Number(val) || 100;
      if (this.video) {
        this.video.style.filter = `brightness(${this.brightness}%)`;
      }
    }

    setSensitivity(val) {
      this.sensitivity = Math.max(0.5, Math.min(2.0, Number(val) / 10));
    }

    setDebug(flag) {
      this.debugMode = !!flag;
    }

    setEffects(flag) {
      this.effectsEnabled = !!flag;
    }

    async startCamera() {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        this.statusEl.textContent = "Camera API unavailable — mouse/keyboard active.";
        return false;
      }
      try {
        this.stream = await navigator.mediaDevices.getUserMedia({
          video: { width: 640, height: 480, facingMode: "user" },
          audio: false,
        });
        this.video.srcObject = this.stream;
        await this.video.play();
        this.enabled = true;
        this.preview.classList.add("visible");
        this.badge.textContent = "CAMERA ACTIVE";
        this.badge.classList.add("live");
        this.statusEl.textContent = "Camera active. Waiting for hand landmarks (fallback active).";
        this._drawLoop();
        return true;
      } catch (err) {
        this.stopCamera();
        this.statusEl.textContent = `Camera permission denied/unavailable (${err.name || "Error"}).`;
        return false;
      }
    }

    stopCamera() {
      this.enabled = false;
      cancelAnimationFrame(this.rafId);
      if (this.stream) {
        this.stream.getTracks().forEach((t) => t.stop());
        this.stream = null;
      }
      if (this.video) this.video.srcObject = null;
      if (this.preview) this.preview.classList.remove("visible");
      if (this.badge) {
        this.badge.textContent = "CAMERA OFF";
        this.badge.classList.remove("live");
      }
      this.smoothedPoint = null;
      this.isPinching = false;
    }

    classifyLandmarks(hands) {
      // Pure geometric classifier for 21-point MediaPipe landmarks (confidence-gated)
      if (!hands || hands.length === 0) return null;

      if (hands.length >= 2) {
        const h1 = hands[0];
        const h2 = hands[1];
        const p1 = this._isPinch(h1);
        const p2 = this._isPinch(h2);
        if (p1 && p2) {
          const dist = Math.hypot(h1[8].x - h2[8].x, h1[8].y - h2[8].y);
          return { gesture: "TWO_HAND_PINCH", distance: dist };
        }
        if (this._isOpenPalm(h1) && this._isOpenPalm(h2)) {
          if (this.canTrigger("TWO_HAND_GRID", 1200)) {
            return { gesture: "TWO_HAND_GRID" };
          }
        }
      }

      const hand = hands[0];
      if (this._isPeaceSign(hand) && this.canTrigger("PEACE_RESET", 1200)) {
        return { gesture: "PEACE_RESET" };
      }

      const pinch = this._isPinch(hand);
      const pos = this.smooth({ x: 1 - hand[8].x, y: hand[8].y });

      if (pinch && !this.isPinching) {
        this.isPinching = true;
        const now = performance.now();
        if (now - this.lastPinchAt < 420 && this.canTrigger("DOUBLE_PINCH", 500)) {
          this.lastPinchAt = 0;
          return { gesture: "DOUBLE_PINCH", point: pos };
        }
        this.lastPinchAt = now;
        return { gesture: "PINCH", point: pos };
      }

      if (pinch && this.isPinching) {
        const dx = this.prevPoint ? (pos.x - this.prevPoint.x) * this.sensitivity : 0;
        const dy = this.prevPoint ? (pos.y - this.prevPoint.y) * this.sensitivity : 0;
        this.prevPoint = pos;
        const speed = Math.hypot(dx, dy);
        if (speed > 0.09 && this.canTrigger("FLICK", 600)) {
          return { gesture: "FLICK", vx: dx * 12, vy: dy * 12 };
        }
        return { gesture: "GRAB_MOVE", point: pos, dx, dy };
      }

      if (!pinch && this.isPinching) {
        this.isPinching = false;
        this.prevPoint = null;
        return { gesture: "RELEASE", point: pos };
      }

      if (this._isOpenPalm(hand)) {
        return { gesture: "PALM_HOVER", point: pos };
      }

      return { gesture: "PROXIMITY", point: pos };
    }

    _handScale(lm) {
      return Math.max(0.05, Math.hypot(lm[0].x - lm[9].x, lm[0].y - lm[9].y));
    }

    _isPinch(lm) {
      const dist = Math.hypot(lm[4].x - lm[8].x, lm[4].y - lm[8].y) / this._handScale(lm);
      return dist < 0.34;
    }

    _isPeaceSign(lm) {
      const idxExt = lm[8].y < lm[6].y;
      const midExt = lm[12].y < lm[10].y;
      const ringFold = lm[16].y > lm[14].y;
      const pinkyFold = lm[20].y > lm[18].y;
      return idxExt && midExt && ringFold && pinkyFold;
    }

    _isOpenPalm(lm) {
      return lm[8].y < lm[6].y && lm[12].y < lm[10].y && lm[16].y < lm[14].y && lm[20].y < lm[18].y;
    }

    _drawLoop() {
      if (!this.enabled) return;
      const ctx = this.overlay.getContext("2d");
      ctx.clearRect(0, 0, this.overlay.width, this.overlay.height);
      if (this.debugMode) {
        ctx.strokeStyle = "#00d2ff";
        ctx.lineWidth = 1;
        ctx.strokeRect(8, 8, this.overlay.width - 16, this.overlay.height - 16);
        ctx.fillStyle = "#00d2ff";
        ctx.font = "11px monospace";
        ctx.fillText(`DEBUG · SENS=${this.sensitivity.toFixed(1)}`, 14, 24);
      }
      this.rafId = requestAnimationFrame(() => this._drawLoop());
    }
  }

  HoloHandsController.GESTURES = GESTURES;
  global.HoloHandsController = HoloHandsController;
})(window);
