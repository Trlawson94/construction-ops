const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';
export type Line = {description:string; inventory_item_id:number|null; unit:string; length_ft:number; width_ft:number; coverage_sqft_per_unit:number; quantity:number; unit_cost:number; waste_pct:number; labor_hours:number; labor_rate:number; equipment_cost:number; subcontract_cost:number};
export type Project = {id:number;name:string;client_name:string;client_email?:string;site_address:string;description?:string};
export type Stock = {id:number;sku:string;name:string;unit:string;unit_cost:number;quantity_on_hand:number;reorder_point:number};
export type Field = {id:number;key:string;label:string;field_type:'text'|'number'|'boolean';required:boolean};
export type Totals = {lines:Array<Line & {extended_total:number}>;materials:number;labor:number;equipment:number;subcontract:number;direct_cost:number;overhead:number;contingency:number;profit:number;tax:number;total:number};
export type QuotePayload={scope_notes:string;line_items:Line[];custom_values:Record<string,string|number|boolean>;overhead_pct:number;profit_pct:number;contingency_pct:number;tax_rate:number};
export type Quote={id:number;quote_number:string;status:string;pricing:Totals};
export class ApiError extends Error {}
export async function request<T>(path:string, options:RequestInit={}, token?:string):Promise<T>{
 const res=await fetch(`${API}${path}`,{...options,headers:{...(options.body instanceof FormData ? {} : {'Content-Type':'application/json'}),...(token?{Authorization:`Bearer ${token}`}:{}) ,...options.headers}});
 if(!res.ok){let msg=`Request failed (${res.status})`;try{const data=await res.json();msg=typeof data.detail==='string'?data.detail:JSON.stringify(data.detail)}catch{}throw new ApiError(msg)}
 return res.json() as Promise<T>;
}
export async function pdf(path:string, token:string, filename:string){
 const res=await fetch(`${API}${path}`,{headers:{Authorization:`Bearer ${token}`}});
 if(!res.ok)throw new ApiError(`PDF download failed (${res.status})`);
 const blob=await res.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}

export async function imageBlob(path: string, token: string) {
 const response = await fetch(`${API}${path}`, {headers: {Authorization: `Bearer ${token}`}});
 if (!response.ok) throw new ApiError('Could not load the photo');
 return response.blob();
}
