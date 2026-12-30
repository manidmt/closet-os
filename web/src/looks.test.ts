import { euros, leerPrecio, llamar, meses } from "./looks";

test.each([["59,99", 59.99], ["59.99 €", 59.99], ["1.200,50", 1200.5], ["12", 12], ["0", 0], ["", null], ["gratis", null], ["-3", null], ["1,2,3", null], [".", null]])("precio %s", (texto, n) => expect(leerPrecio(texto)).toBe(n));

test("meses de un año a otro, con febrero bisiesto", () => {
  const m = meses("2027-12-24", "2028-02-03");
  expect(m.map((x) => [x.mes, x.dias.length])).toEqual([["2027-12", 31], ["2028-01", 31], ["2028-02", 29]]);
  expect(m[2].dias[0]).toBe("2028-02-01");
});

test("nombres que no se repiten", () => {
  expect([llamar({ tipo: "vaquero", tono: "vaquero claro" }), llamar({ tipo: "polo", tono: "negro" }), llamar({ tipo: "polo", tono: "" })]).toEqual(["vaquero claro", "polo en negro", "polo"]);
  expect(euros(16.3)).toBe("16,30 €");
});
