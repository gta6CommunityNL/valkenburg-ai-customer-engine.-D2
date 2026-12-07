import React from "react";
export const metadata = { title: "VV Intelligence", description: "Customer Simulation Engine" };
export default function RootLayout({children}:{children:React.ReactNode}) {
  return <html lang="nl"><body style={{margin:0,fontFamily:"Arial,sans-serif",background:"#f5f6f8",color:"#17202a"}}>{children}</body></html>;
}
