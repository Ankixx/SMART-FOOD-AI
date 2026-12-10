import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import GovernancePage, { ResultChart } from "./Governance.jsx";
import { AuthContext } from "./authContext.js";

describe("Governance",()=>{
  it("renders measured chart values and honest empty states",()=>{
    render(<><ResultChart chart={{title:"Accuracy",unit:"Percent",rows:[{label:"NOVA",value:86.31}]}}/><ResultChart chart={{title:"Confidence",rows:[]}}/></>);
    expect(screen.getByRole("img",{name:"NOVA: 86.31 Percent"})).toBeInTheDocument();
    expect(screen.getByText("Data currently unavailable.")).toBeInTheDocument();
  });
  it("saves an edited rule as a new inactive version",async()=>{
    const config={rule_label:"Screening",category:"nutrition",description:"Test",references:[],per_100g:{high_sugar_g:15},per_100ml:{high_sugar_g:7.5},condition_multipliers:{},min_completeness_for_buy:0.4,min_ocr_confidence_for_buy:0.65,explanation_templates:{"VERIFY BEFORE BUYING":"Inspect label"}};
    const request=vi.fn().mockResolvedValue({items:[],defaults:config,active_version:"default"});
    render(<AuthContext.Provider value={{request,permissions:["recommendations:write"]}}><GovernancePage mode="rules"/></AuthContext.Provider>);
    fireEvent.click(await screen.findByText("Create rule version"));
    fireEvent.change(screen.getByLabelText("version_tag"),{target:{value:"v2"}});
    fireEvent.click(screen.getByText("Save inactive version"));
    await waitFor(()=>expect(request).toHaveBeenCalledWith("/admin/governance/rules",expect.objectContaining({method:"POST",body:expect.objectContaining({version_tag:"v2",rules_config:config})})));
  });
  it("hides mutation controls for read-only roles",async()=>{
    const request=vi.fn().mockResolvedValue({items:[],defaults:{},active_version:"default"});
    render(<AuthContext.Provider value={{request,permissions:["recommendations:read"]}}><GovernancePage mode="rules"/></AuthContext.Provider>);
    await screen.findByText(/Effective version/);
    expect(screen.queryByText("Create rule version")).not.toBeInTheDocument();
  });
});
