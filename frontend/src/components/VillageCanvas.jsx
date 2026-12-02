import { useEffect, useRef } from "react";

const WIDTH = 720, HEIGHT = 440, STOP_MS = 0, WALK_SPEED = 32;
// Household waypoints in front of the visible village houses with curved control points
const SEGMENTS = [
  { point: [472, 345], ctrl: [540, 280], next: [590, 195] },
  { point: [590, 195], ctrl: [500, 170], next: [385, 148] },
  { point: [385, 148], ctrl: [290, 220], next: [240, 360] },
  { point: [240, 360], ctrl: [355, 400], next: [472, 345] },
];

function evalQuadBezier(p0, c, p1, t) {
  const mt = 1 - t;
  return [
    mt * mt * p0[0] + 2 * mt * t * c[0] + t * t * p1[0],
    mt * mt * p0[1] + 2 * mt * t * c[1] + t * t * p1[1],
  ];
}

function quadBezierLength(p0, c, p1, steps = 20) {
  let len = 0;
  let prev = p0;
  for (let i = 1; i <= steps; i++) {
    const pt = evalQuadBezier(p0, c, p1, i / steps);
    len += Math.hypot(pt[0] - prev[0], pt[1] - prev[1]);
    prev = pt;
  }
  return len;
}

const ROUTE = SEGMENTS.map((seg, index) => {
  const prev = SEGMENTS[(index - 1 + SEGMENTS.length) % SEGMENTS.length];
  const distance = quadBezierLength(seg.point, seg.ctrl, seg.next);
  const startFacing = seg.ctrl[0] >= seg.point[0] ? 1 : -1;
  const arrivalFacing = prev.next[0] >= prev.ctrl[0] ? 1 : -1;
  return { ...seg, walkMs: (distance / WALK_SPEED) * 1000, startFacing, arrivalFacing };
});
const LOOP_MS = ROUTE.reduce((total, segment) => total + STOP_MS + segment.walkMs, 0);

function getSurveyorPosition(elapsed) {
  let time = ((elapsed % LOOP_MS) + LOOP_MS) % LOOP_MS;
  for (const { point, ctrl, next, walkMs, startFacing, arrivalFacing } of ROUTE) {
    if (time < STOP_MS) {
      return { x: point[0], y: point[1], walking: false, walkTime: 0, walkProgress: 0, facing: arrivalFacing };
    }
    time -= STOP_MS;
    if (time < walkMs) {
      const progress = time / walkMs;
      const eased = progress * progress * (3 - 2 * progress);
      const [x, y] = evalQuadBezier(point, ctrl, next, eased);
      // Tangent x along the quadratic Bezier to turn smoothly toward movement direction
      const dx = 2 * (1 - eased) * (ctrl[0] - point[0]) + 2 * eased * (next[0] - ctrl[0]);
      const targetFacing = Math.abs(dx) > 4 ? (dx > 0 ? 1 : -1) : startFacing;
      const turnT = Math.min(1, time / 240);
      const turnEased = turnT * turnT * (3 - 2 * turnT);
      const smoothFacing = arrivalFacing + (targetFacing - arrivalFacing) * turnEased;
      return {
        x,
        y,
        walking: true,
        walkTime: time,
        walkProgress: progress,
        facing: Math.abs(smoothFacing) < 0.22 ? (targetFacing * 0.22) : smoothFacing,
      };
    }
    time -= walkMs;
  }
  return { x: SEGMENTS[0].point[0], y: SEGMENTS[0].point[1], walking: false, walkTime: 0, walkProgress: 0, facing: 1 };
}

function polygon(ctx, points, color) {
  ctx.fillStyle = color;
  ctx.beginPath();
  points.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
  ctx.closePath();
  ctx.fill();
}

function ellipse(ctx, x, y, rx, ry, color) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
  ctx.fill();
}

function roundedRect(ctx, x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y); ctx.lineTo(x + width - r, y); ctx.quadraticCurveTo(x + width, y, x + width, y + r);
  ctx.lineTo(x + width, y + height - r); ctx.quadraticCurveTo(x + width, y + height, x + width - r, y + height);
  ctx.lineTo(x + r, y + height); ctx.quadraticCurveTo(x, y + height, x, y + height - r);
  ctx.lineTo(x, y + r); ctx.quadraticCurveTo(x, y, x + r, y); ctx.closePath();
}

function house(ctx, x, y, scale = 1) {
  ctx.save(); ctx.translate(x, y); ctx.scale(scale, scale);
  ellipse(ctx, 49, 95, 65, 15, "#c2c9b5");
  polygon(ctx, [[0, 35], [50, 5], [100, 35], [100, 85], [50, 106], [0, 80]], "#dfc4ae");
  polygon(ctx, [[50, 5], [105, 34], [100, 40], [50, 13], [-4, 40], [-7, 34]], "#ac978b");
  polygon(ctx, [[50, 13], [100, 40], [100, 85], [50, 106]], "#ead5bd");
  polygon(ctx, [[70, 67], [84, 60], [84, 91], [70, 97]], "#baa89b");
  ctx.fillStyle = "#f8f5e9"; ctx.fillRect(17, 49, 16, 17);
  ctx.restore();
}

function tree(ctx, x, y, scale = 1) {
  ctx.save(); ctx.translate(x, y); ctx.scale(scale, scale);
  ctx.fillStyle = "#bda990"; ctx.fillRect(-4, -25, 8, 34);
  ellipse(ctx, 0, -32, 20, 21, "#c8d0b9");
  ellipse(ctx, -10, -43, 9, 9, "#d6dbc8");
  ctx.restore();
}

function person(ctx, x, y) {
  ctx.save(); ctx.translate(x, y);
  ellipse(ctx, 0, 3, 14, 4, "rgba(90,78,65,.18)");
  ctx.lineWidth = 5; ctx.lineCap = "round"; ctx.strokeStyle = "#81796e";
  ctx.beginPath(); ctx.moveTo(-4, -14); ctx.lineTo(-6, 0); ctx.moveTo(4, -14); ctx.lineTo(6, 0); ctx.stroke();
  ctx.fillStyle = "#dbc3a6"; roundedRect(ctx, -9, -35, 18, 22, 6); ctx.fill();
  ellipse(ctx, 0, -42, 9, 10, "#d8a58e");
  ctx.fillStyle = "#83746b"; ctx.beginPath(); ctx.arc(0, -44, 9, Math.PI, 0); ctx.fill();
  ctx.restore();
}

function drawLimb(ctx, x1, y1, x2, y2, width, colorStart, colorEnd) {
  const grad = ctx.createLinearGradient(x1 - 3, y1, x2 + 3, y2);
  grad.addColorStop(0, colorStart);
  grad.addColorStop(1, colorEnd);
  ctx.lineWidth = width;
  ctx.lineCap = "round";
  ctx.strokeStyle = grad;
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();
}

function drawSurveyor3D(ctx, x, y, options = {}) {
  const {
    walking = false,
    walkTime = 0,
    walkProgress = 0,
    facing = 1,
    elapsed = 0,
    reducedMotion = false,
  } = options;

  // Depth-based perspective scaling: closer (bottom) larger, distant (top) smaller
  const depthScale = 0.86 + Math.max(0, Math.min(1, (y - 148) / (345 - 148))) * 0.24;
  const strideEnvelope = walking ? Math.sin(walkProgress * Math.PI) : 0;
  const gait = walking ? Math.sin(walkTime * 0.014) * strideEnvelope : 0;
  const legSwing = gait * 6;
  const armSwing = gait * 5;
  const bounce = walking ? Math.abs(Math.sin(walkTime * 0.014)) * -2.0 * strideEnvelope : 0;
  const bubbleFloat = reducedMotion ? 0 : Math.sin(elapsed * 0.0032) * 2.5;

  ctx.save();
  ctx.translate(x, y);
  ctx.scale(depthScale, depthScale);

  // Smooth elliptical ground shadow aligned with feet
  const shadowScale = 1 - Math.abs(bounce) * 0.035;
  const shadowGrad = ctx.createRadialGradient(0, 3, 2, 0, 3, 17 * shadowScale);
  shadowGrad.addColorStop(0, "rgba(73,55,47,0.28)");
  shadowGrad.addColorStop(0.6, "rgba(73,55,47,0.13)");
  shadowGrad.addColorStop(1, "rgba(73,55,47,0)");
  ctx.fillStyle = shadowGrad;
  ctx.beginPath();
  ctx.ellipse(0, 3, 17 * shadowScale, 5.2 * shadowScale, 0, 0, Math.PI * 2);
  ctx.fill();

  // Character body group (faces direction of movement)
  ctx.save();
  ctx.scale(facing, 1);

  // Back leg (darker for depth)
  const backFootX = -2 - legSwing;
  const backFootY = walking ? Math.min(0, -Math.max(0, -gait) * 2.2) : 0;
  drawLimb(ctx, -2, -14 + bounce, backFootX, backFootY, 5.4, "#5d554d", "#4c453e");
  ellipse(ctx, backFootX + 1.5, backFootY + 0.5, 4.2, 2.2, "#46362e");

  // Back arm (darker for depth, swings opposite to front leg)
  const backHandX = -3 + armSwing;
  const backHandY = -16 + bounce;
  drawLimb(ctx, -3, -29 + bounce, backHandX, backHandY, 4.6, "#9e735f", "#8a604d");
  ellipse(ctx, backHandX, backHandY, 2.6, 2.6, "#b4836d");

  // Apply subtle vertical body bounce
  ctx.save();
  ctx.translate(0, bounce);

  // 3D Field-Survey Backpack on the back side (-x)
  const packGrad = ctx.createLinearGradient(-15, -35, -5, -13);
  packGrad.addColorStop(0, "#8f7e6e");
  packGrad.addColorStop(0.55, "#746558");
  packGrad.addColorStop(1, "#5c4f45");
  ctx.fillStyle = packGrad;
  roundedRect(ctx, -15, -35, 10, 21, 4);
  ctx.fill();
  // Backpack top flap highlight & strap accent
  ctx.fillStyle = "#a59382";
  roundedRect(ctx, -14.5, -35, 9, 6, 3);
  ctx.fill();
  ctx.fillStyle = "#c78368";
  ctx.fillRect(-12, -29, 4, 2.2);

  // 3D Torso with soft gradient (brighter front, darker back/side)
  const torsoGrad = ctx.createLinearGradient(-10, -37, 10, -13);
  torsoGrad.addColorStop(0, "#8f6553");
  torsoGrad.addColorStop(0.45, "#bd917c");
  torsoGrad.addColorStop(1, "#d69b80");
  ctx.fillStyle = torsoGrad;
  roundedRect(ctx, -9.5, -37, 19, 24, 7.5);
  ctx.fill();

  // 3D Field-Survey Vest overlay (sage-olive with front highlight & pocket)
  const vestGrad = ctx.createLinearGradient(-8, -36, 9, -15);
  vestGrad.addColorStop(0, "#5e684e");
  vestGrad.addColorStop(0.55, "#768263");
  vestGrad.addColorStop(1, "#8d9979");
  ctx.fillStyle = vestGrad;
  roundedRect(ctx, -8.5, -35, 17, 20, 6);
  ctx.fill();
  // Vest front opening & pocket detail
  ctx.fillStyle = "#c99279";
  ctx.fillRect(1, -35, 3, 20);
  ctx.fillStyle = "#626d52";
  roundedRect(ctx, 4.5, -24, 4, 5, 1);
  ctx.fill();

  // Front leg (lighter 3D shading)
  const frontFootX = 2.5 + legSwing;
  const frontFootY = walking ? Math.min(0, -Math.max(0, gait) * 2.2) : 0;
  drawLimb(ctx, 2.5, -14, frontFootX, frontFootY - bounce, 5.6, "#8c8377", "#6f675d");
  ellipse(ctx, frontFootX + 1.8, frontFootY - bounce + 0.5, 4.4, 2.3, "#544137");
  ellipse(ctx, frontFootX + 2.5, frontFootY - bounce, 2.2, 1.0, "rgba(255,253,247,0.18)");

  // Neck & 3D Rounded Head (with subtle natural head nod/tilt while walking)
  const headTilt = walking ? Math.sin(walkTime * 0.014) * 0.045 * strideEnvelope : 0;
  ctx.fillStyle = "#b5826c";
  roundedRect(ctx, -3, -40, 6, 5, 2);
  ctx.fill();

  ctx.save();
  ctx.translate(0, -40);
  ctx.rotate(headTilt);

  const headGrad = ctx.createRadialGradient(3, -9, 1.5, 0, -6, 12);
  headGrad.addColorStop(0, "#ecc1aa");
  headGrad.addColorStop(0.55, "#d8a58e");
  headGrad.addColorStop(1, "#a7755f");
  ctx.fillStyle = headGrad;
  ctx.beginPath();
  ctx.ellipse(0.5, -6, 9.5, 10.5, 0, 0, Math.PI * 2);
  ctx.fill();

  // 3D Sculpted Hair (darker back/side + soft top sheen)
  const hairGrad = ctx.createLinearGradient(-9, -16, 8, -2);
  hairGrad.addColorStop(0, "#554840");
  hairGrad.addColorStop(0.5, "#7b6c62");
  hairGrad.addColorStop(1, "#948479");
  ctx.fillStyle = hairGrad;
  ctx.beginPath();
  ctx.arc(0, -7.5, 9.6, Math.PI * 0.85, Math.PI * 2.02);
  ctx.quadraticCurveTo(-5, -5, -8.5, -1.5);
  ctx.closePath();
  ctx.fill();

  // Subtle eye indicating facing direction
  ctx.fillStyle = "#49372f";
  ctx.beginPath();
  ctx.arc(5.2, -6.2, 1.15, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  // Front arm (bent, holding 3D clipboard forward with subtle swing)
  const elbowX = 3 - armSwing * 0.35;
  const elbowY = -23;
  const handX = 9.5 - armSwing * 0.45;
  const handY = -26;
  drawLimb(ctx, 2.5, -31, elbowX, elbowY, 4.8, "#d59b80", "#b8826a");
  drawLimb(ctx, elbowX, elbowY, handX, handY, 4.5, "#dca389", "#c28c74");
  ellipse(ctx, handX, handY, 2.7, 2.7, "#e2af96");

  // 3D Clipboard with clip attached to front hand
  ctx.save();
  ctx.translate(handX + 1, handY - 7);
  ctx.rotate(-0.14 + armSwing * 0.015);
  // 3D extruded board side/shadow
  ctx.fillStyle = "#7c695b";
  roundedRect(ctx, -1.8, 1.5, 13.5, 17, 2);
  ctx.fill();
  // Board face
  const boardGrad = ctx.createLinearGradient(0, 0, 13, 17);
  boardGrad.addColorStop(0, "#c2a792");
  boardGrad.addColorStop(1, "#9d836f");
  ctx.fillStyle = boardGrad;
  roundedRect(ctx, 0, 0, 13, 16.5, 2);
  ctx.fill();
  // Cream paper sheet
  ctx.fillStyle = "#fffdf4";
  roundedRect(ctx, 1.6, 2.4, 9.8, 12.6, 1);
  ctx.fill();
  // Survey lines on paper
  ctx.strokeStyle = "#d5cbc0";
  ctx.lineWidth = 0.9;
  ctx.beginPath();
  ctx.moveTo(3, 5.5); ctx.lineTo(9.8, 5.5);
  ctx.moveTo(3, 8.2); ctx.lineTo(9.8, 8.2);
  ctx.moveTo(3, 10.9); ctx.lineTo(8.2, 10.9);
  ctx.stroke();
  // 3D Top Clip
  ctx.fillStyle = "#6c5b4f";
  roundedRect(ctx, 3.6, -1.4, 5.8, 3.2, 1);
  ctx.fill();
  ctx.fillStyle = "#dfd0c2";
  ctx.fillRect(4.5, -0.7, 4, 1);
  ctx.restore();

  ctx.restore(); // end bounce
  ctx.restore(); // end facing mirror

  // Gently floating status bubble (always upright & readable)
  ctx.save();
  ctx.translate(0, bounce + bubbleFloat);
  ctx.shadowColor = "rgba(73,55,47,0.12)";
  ctx.shadowBlur = 8;
  ctx.shadowOffsetY = 3;
  ctx.fillStyle = "rgba(255,253,247,0.95)";
  roundedRect(ctx, -52, -91, 104, 25, 10);
  ctx.fill();
  ctx.shadowColor = "transparent";
  ctx.strokeStyle = "rgba(186,169,155,0.45)";
  ctx.lineWidth = 1;
  ctx.stroke();
  // Bubble pointer tail
  ctx.fillStyle = "rgba(255,253,247,0.95)";
  ctx.beginPath();
  ctx.moveTo(-5, -66.5);
  ctx.lineTo(0, -61.5);
  ctx.lineTo(5, -66.5);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = "#786a5e";
  ctx.font = "11px sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("Taking survey...", 0, -75);
  ctx.restore();

  ctx.restore();
}

function drawScene(ctx, elapsed, reducedMotion) {
  ctx.fillStyle = "#ebeddf"; ctx.fillRect(0, 0, WIDTH, HEIGHT);
  ellipse(ctx, 100, 25, 170, 90, "#e2e6d6"); ellipse(ctx, 635, 20, 180, 95, "#e2e6d6");
  polygon(ctx, [[270, 0], [355, 0], [405, 440], [320, 440]], "#e2d9c8");
  polygon(ctx, [[0, 240], [720, 190], [720, 260], [0, 310]], "#ded5c5");
  ctx.strokeStyle = "#f8f5e9"; ctx.lineWidth = 4; ctx.setLineDash([13, 12]);
  ctx.beginPath(); ctx.moveTo(0, 275); ctx.lineTo(720, 225); ctx.stroke(); ctx.setLineDash([]);
  house(ctx, 300, 28, .95); house(ctx, 535, 75, .95); house(ctx, 487, 290, 1.05); house(ctx, 175, 300, .8);
  tree(ctx, 275, 180, .8); tree(ctx, 635, 135, .85); tree(ctx, 150, 355, .8); tree(ctx, 675, 350, .8);
  person(ctx, 568, 246); person(ctx, 290, 375);
  const position = reducedMotion
    ? { x: SEGMENTS[0].point[0], y: SEGMENTS[0].point[1], walking: false, walkTime: 0, walkProgress: 0, facing: 1 }
    : getSurveyorPosition(elapsed);
  drawSurveyor3D(ctx, position.x, position.y, {
    walking: position.walking,
    walkTime: position.walkTime,
    walkProgress: position.walkProgress,
    facing: position.facing,
    elapsed,
    reducedMotion,
  });
}

export default function VillageCanvas({ onVisit }) {
  const canvasRef = useRef(null);
  useEffect(() => {
    const canvas = canvasRef.current, ctx = canvas.getContext("2d");
    if (!ctx) return undefined;
    let frameId, previousTime, elapsed = 0, visits = 0;
    const resize = () => {
      const ratio = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      const width = Math.max(1, Math.round(rect.width * ratio));
      const height = Math.max(1, Math.round(rect.height * ratio));
      if (canvas.width !== width) canvas.width = width;
      if (canvas.height !== height) canvas.height = height;
    };
    const paint = () => {
      const scale = Math.min(canvas.width / WIDTH, canvas.height / HEIGHT);
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#ebeddf"; ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.setTransform(scale, 0, 0, scale, (canvas.width - WIDTH * scale) / 2, (canvas.height - HEIGHT * scale) / 2);
      drawScene(ctx, elapsed, false);
    };
    const draw = (timestamp) => {
      if (previousTime !== undefined) {
        elapsed += Math.min(Math.max(0, timestamp - previousTime), 100);
      }
      let completed = Math.floor(elapsed / LOOP_MS) * ROUTE.length;
      let remainder = elapsed % LOOP_MS;
      for (const segment of ROUTE) {
        const duration = STOP_MS + segment.walkMs;
        if (remainder < duration) break;
        remainder -= duration;
        completed += 1;
      }
      if (completed > visits) {
        visits = completed;
        onVisit(completed);
      }
      previousTime = timestamp;
      paint();
      frameId = requestAnimationFrame(draw);
    };
    const updateAnimation = () => {
      cancelAnimationFrame(frameId);
      previousTime = undefined;
      resize();
      paint();
      if (!document.hidden) frameId = requestAnimationFrame(draw);
    };
    const handleResize = () => { resize(); paint(); };
    const observer = new ResizeObserver(handleResize);
    observer.observe(canvas);
    window.addEventListener("resize", handleResize);
    document.addEventListener("visibilitychange", updateAnimation);
    updateAnimation();
    return () => {
      cancelAnimationFrame(frameId);
      observer.disconnect();
      window.removeEventListener("resize", handleResize);
      document.removeEventListener("visibilitychange", updateAnimation);
    };
  }, [onVisit]);
  return <canvas ref={canvasRef} className="village-art" aria-hidden="true" />;
}
