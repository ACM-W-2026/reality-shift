import { apiFetch, ApiError } from '../../services/api'
import type { components } from '../../types/api.generated'
export type TeamState=components['schemas']['TeamState']
export type Session=components['schemas']['Session']
export async function request<T>(path:`/${string}`, token?:string, body?:unknown, signal?:AbortSignal):Promise<T>{
 const response=await apiFetch(path,{method:body===undefined?'GET':'POST',headers:body===undefined?undefined:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body),signal},token)
 if(!response.ok){const data=await response.json().catch(()=>null);throw new ApiError(response.status,data?.error?.code??'request_failed')}
 return await response.json() as T
}
export const login=(code:string)=>request<Session>('/api/v1/auth/team',undefined,{code})
export const state=(token:string,signal?:AbortSignal)=>request<TeamState>('/api/v1/state',token,undefined,signal)
