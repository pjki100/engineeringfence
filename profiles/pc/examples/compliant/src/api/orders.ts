import { request } from '@/utils/request';
export function listOrders(query: Record<string, unknown>) {
  return request.get({ url: '/orders/list', params: query });
}
