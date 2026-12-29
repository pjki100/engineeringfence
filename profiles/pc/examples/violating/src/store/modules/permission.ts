const modules = import.meta.glob('./../../pages/**/*.vue');
export function loadView(name: string) {
  return modules[name];
}
