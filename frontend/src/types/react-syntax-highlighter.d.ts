declare module 'react-syntax-highlighter/dist/esm/prism-async-light' {
  import type { PrismAsyncLight } from 'react-syntax-highlighter'
  const Highlighter: typeof PrismAsyncLight
  export default Highlighter
}

declare module 'react-syntax-highlighter/dist/esm/styles/prism/one-dark' {
  import type { CSSProperties } from 'react'
  const style: Record<string, CSSProperties>
  export default style
}

declare module 'react-syntax-highlighter/dist/esm/styles/prism/one-light' {
  import type { CSSProperties } from 'react'
  const style: Record<string, CSSProperties>
  export default style
}
