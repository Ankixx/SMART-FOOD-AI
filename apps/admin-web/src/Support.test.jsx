import {render,screen,fireEvent,waitFor} from "@testing-library/react";
import {MemoryRouter} from "react-router-dom";
import {expect,it,vi} from "vitest";
import {AuthContext} from "./authContext.js";
import {SupportList} from "./Support.jsx";

function renderPage(mode,request) {
  render(<MemoryRouter><AuthContext.Provider value={{request}}><SupportList mode={mode}/></AuthContext.Provider></MemoryRouter>);
}

it("filters complaint records and displays a navigable ticket",async()=>{
  const request=vi.fn().mockResolvedValue({items:[{id:"1",ticket:"SF-CMP-1",product:"Oats",status:"Submitted",created:"2026-12-10"}],total:1});
  renderPage("complaints",request);
  expect(await screen.findByRole("link",{name:/SF-CMP-1/})).toHaveAttribute("href","/complaints/1");
  fireEvent.change(screen.getByLabelText("Search"),{target:{value:"Oats"}});
  await waitFor(()=>expect(request).toHaveBeenCalledWith(expect.stringContaining("q=Oats")));
});

it("shows an empty notification history",async()=>{
  renderPage("notifications",vi.fn().mockResolvedValue({items:[],total:0}));
  expect(await screen.findByText("No matching records.")).toBeVisible();
  expect(screen.getByText("Next")).toBeDisabled();
});

it("shows report access failures",async()=>{
  renderPage("reports",vi.fn().mockRejectedValue(new Error("Record unavailable.")));
  expect(await screen.findByRole("alert")).toHaveTextContent("Record unavailable.");
});
