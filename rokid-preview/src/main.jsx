import React from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.jsx";
import { ComicReader } from "./ComicReader.jsx";
import "./styles.css";

const issue = new URLSearchParams(location.search).get('comic')==='1'
if (issue) document.title='风暴海岸 · 第一章 · 条漫'
createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    {issue ? <ComicReader standalone onBack={()=>location.assign('./')}/> : <App />}
  </React.StrictMode>,
);
