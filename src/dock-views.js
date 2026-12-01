// Points in the dock's tangent frame. One radial cell spans 1.4 viewer units.
const views = {
  exterior: { target: [0, 3.6, .0], eye: [24, 15, 22], height: 8.5, width: 9.9 },
  gantries: { target: [.45, 7.5, 1.6], eye: [-19, 14, 15], height: 5.3, width: 7.4 },
  deck: { target: [2, 1.35, 4], eye: [12, 5.4, 22], height: 3.1, width: 5.3 },
};

export function dockView(id, aspect) {
  const v = Object.hasOwn(views, id) ? views[id] : views.exterior;
  return { target: v.target, eye: v.eye, halfHeight: Math.max(v.height, v.width / aspect) };
}
