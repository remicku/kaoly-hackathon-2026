// Appels à l'API, toujours sur des chemins relatifs (/api/...) : même origine en prod comme en dev.

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(method: 'GET' | 'POST', path: string, body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Le serveur ne répond pas. Vérifiez la connexion puis réessayez.')
  }
  if (!res.ok) {
    let message = `Le serveur a renvoyé une erreur ${res.status}.`
    try {
      const data = await res.json()
      if (typeof data?.detail === 'string') message = data.detail
    } catch {
      // réponse non JSON : on garde le message par défaut
    }
    throw new ApiError(res.status, message)
  }
  return (await res.json()) as T
}

export const get = <T>(path: string) => request<T>('GET', path)
export const post = <T>(path: string, body: unknown = {}) => request<T>('POST', path, body)
