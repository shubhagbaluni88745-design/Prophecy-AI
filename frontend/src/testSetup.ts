import "@testing-library/jest-dom";

// Polyfill SVG createSVGRect in JSDOM so Leaflet's SVG vector renderer works in unit tests
if (typeof SVGElement !== "undefined" && !("createSVGRect" in SVGElement.prototype)) {
  Object.defineProperty(SVGElement.prototype, "createSVGRect", {
    value: () => ({}),
    configurable: true,
  });
}
