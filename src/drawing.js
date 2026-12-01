import { meshModule } from './geometry.js';

// Project the same exposed faces as the 3D viewer onto a drafting plane.
// Sorting by camera depth lets a plain 2D canvas draw the hull without WebGL.
export function drawModule(canvas, data, { cutaway, angle, zoom }) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const { positions, colors } = meshModule(data, { cutaway });
  const berthAngle = (Number(data.id.slice(1)) - .5) * Math.PI / 30;
  const bearing = angle - berthAngle;
  const cos = Math.cos(bearing);
  const sin = Math.sin(bearing);
  const faces = [];
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;

  // Each group of two triangles describes one rectangular face.
  for (let i = 0; i < positions.length; i += 18) {
    const points = [];
    let depth = 0;
    for (const j of [i, i + 3, i + 6, i + 15]) {
      const [x, y, z] = positions.slice(j, j + 3);
      const side = x * cos - z * sin;
      const forward = x * sin + z * cos;
      const height = forward * .52 - y * .85;
      points.push([side, height]);
      depth += forward * .85 + y * .52;
      minX = Math.min(minX, side); maxX = Math.max(maxX, side);
      minY = Math.min(minY, height); maxY = Math.max(maxY, height);
    }
    const top = positions[i + 1] === positions[i + 4] && positions[i + 1] === positions[i + 7];
    const shade = top ? 1.06 : Math.abs(points[1][0] - points[0][0]) > .1 ? .86 : .73;
    const hex = parseInt(colors[i / 3].slice(1), 16);
    const rgb = [hex >> 16, (hex >> 8) & 255, hex & 255].map(c => Math.min(255, Math.round(c * shade)));
    faces.push({ points, depth, color: 'rgb(' + rgb.join(',') + ')' });
  }

  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const scale = zoom * .83 * Math.min(canvas.width / (maxX - minX), canvas.height / (maxY - minY));
  const offsetX = (canvas.width - (maxX + minX) * scale) / 2;
  const offsetY = (canvas.height - (maxY + minY) * scale) / 2;
  ctx.lineWidth = 1.3;
  ctx.strokeStyle = '#253a35';
  ctx.lineJoin = 'round';
  for (const face of faces.sort((a, b) => a.depth - b.depth)) {
    ctx.beginPath();
    face.points.forEach(([x, y], index) => {
      const px = offsetX + x * scale, py = offsetY + y * scale;
      if (index === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    });
    ctx.closePath();
    ctx.fillStyle = face.color;
    ctx.fill();
    ctx.stroke();
  }
}
