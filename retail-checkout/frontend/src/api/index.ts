import axios from 'axios'

const api = axios.create({baseURL: '/api', timeout: 15000})

api.interceptors.response.use(
    res => res,
    err => {
        const msg = err.response?.data?.message || '网络异常，请重试'
        console.error('[API Error]', msg)
        // 把后端中文提示透传给各视图的 e.message
        err.message = msg
        return Promise.reject(err)
    }
)

export function getErrorMessage(e: any, fallback = '请重试'): string {
    return e?.response?.data?.message || e?.message || fallback
}

export default api
