import merge from 'lodash/merge';
import type { EChartsOption } from 'echarts';
export function format(a: Record<string, unknown>, b: Record<string, unknown>) {
  return merge(a, b);
}
export type ChartOption = EChartsOption;
