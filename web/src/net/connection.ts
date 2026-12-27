import { createContext, useContext } from 'react'

export const OfflineContext = createContext(false)

/** Whether the server cannot be reached, as far as is known. */
export const useOffline = () => useContext(OfflineContext)
