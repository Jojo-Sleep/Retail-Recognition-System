import axios from 'axios'

const api = axios.create({baseURL: '/api', timeout: 15000})

api.interceptors.response.use(
    res => res,
    err => {
        const msg = err.response?.data?.message || "网络异常，请重试"
        console.error('[API Error]', msg)
        return Promise.reject(err)
    }
)
export default api