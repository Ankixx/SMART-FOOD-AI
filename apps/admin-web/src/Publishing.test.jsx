import {render,screen,fireEvent,waitFor} from "@testing-library/react";
import {MemoryRouter,Routes,Route} from "react-router-dom";
import {expect,it,vi} from "vitest";
import {AuthContext} from "./authContext.js";
import {PublishingList,PublishingAnalytics,ContentDetail,ReleaseDetail,CreatePublishing} from "./Publishing.jsx";

function page(component,request,path="/",route="*") {
  render(<MemoryRouter initialEntries={[path]}><AuthContext.Provider value={{request,permissions:["releases:read","releases:write","releases:publish","content:read","content:write","content:publish"]}}>
    <Routes><Route path={route} element={component}/></Routes></AuthContext.Provider></MemoryRouter>);
}
const content = {slug:"privacy",title:"Privacy",body:"Reviewed plain text",kind:"privacy",locale:"en",status:"draft",revision:1,published_version:null,history:[],versions:[{version:1,title:"Privacy",body:"Reviewed plain text"}]};

it("filters releases and links to their history",async()=>{
  const request = vi.fn().mockResolvedValue({items:[{id:"1",version_name:"1.0.0",status:"draft",signature_status:"unavailable",file_size_bytes:null}],total:1});
  page(<PublishingList/>,request);
  expect(await screen.findByRole("link",{name:"1.0.0"})).toHaveAttribute("href","/releases/1");
  fireEvent.change(screen.getByLabelText("Search"),{target:{value:"1.0"}});
  fireEvent.change(screen.getByLabelText("Status"),{target:{value:"validated"}});
  await waitFor(()=>expect(request).toHaveBeenCalledWith(expect.stringContaining("status=validated")));
  expect(screen.getByText("Next")).toBeDisabled();
});

it("shows honest empty analytics and unavailable downloads",async()=>{
  page(<PublishingAnalytics/>,vi.fn().mockResolvedValue({total:0,status:{draft:0},file_sizes:{},history:{},validation:{},content:{},faq:{},downloads:null}));
  expect(await screen.findByText("No releases recorded.")).toBeVisible();
  expect(screen.getByText(/completed downloads are not reliably measured/)).toBeVisible();
});

it("requires legal approval reference and explicit confirmation",async()=>{
  const request = vi.fn().mockResolvedValue(content);
  page(<ContentDetail/>,request,"/website/privacy","/website/:slug");
  fireEvent.click(await screen.findByText("Publish saved version"));
  expect(screen.getByText("Confirm")).toBeDisabled();
  expect(screen.getByText("Cancel")).not.toBeDisabled();
  fireEvent.change(screen.getByLabelText("Approval reference"),{target:{value:"Reviewer approval TEST-42"}});
  fireEvent.click(screen.getByLabelText("This saved version has been reviewed and approved."));
  fireEvent.click(screen.getByText("Confirm"));
  await waitFor(()=>expect(request).toHaveBeenCalledWith("/admin/publishing/content/privacy/actions",expect.objectContaining({body:expect.objectContaining({action:"publish",confirmation:true,review_reference:"Reviewer approval TEST-42"})})));
});

it("saves draft edits and safely previews text",async()=>{
  const request = vi.fn().mockResolvedValue({...content,kind:"about"});
  page(<ContentDetail/>,request,"/website/privacy","/website/:slug");
  fireEvent.change(await screen.findByLabelText("Body / answer"),{target:{value:'<img src=x onerror="alert(1)">'}});
  fireEvent.click(screen.getByText("Draft preview"));
  expect(document.querySelector(".publishing-preview img")).toBeNull();
  expect(screen.getByText("Publish saved version")).toBeDisabled();
  fireEvent.click(screen.getByText("Save draft revision"));
  await waitFor(()=>expect(request).toHaveBeenCalledWith("/admin/publishing/content/privacy",expect.objectContaining({method:"PATCH",body:expect.objectContaining({expected_revision:1})})));
});

it("uploads APK bytes with progress and displays validation failure",async()=>{
  const row = {id:"1",version_name:"1.0",version_code:1,status:"draft",revision:1,signature_status:"unavailable",history:[],publication_blocker:"Approved certificate required"};
  const request = vi.fn().mockImplementation((path,options)=>{
    if(options?.method==="PUT") {options.onUploadProgress(100);return Promise.reject(new Error("APK signature rejected."));}
    return Promise.resolve(row);
  });
  page(<ReleaseDetail/>,request,"/releases/1","/releases/:id");
  const file = new File(["invalid"],"invalid.apk",{type:"application/vnd.android.package-archive"});
  fireEvent.change(await screen.findByLabelText("APK file"),{target:{files:[file]}});
  fireEvent.submit(screen.getByText("Upload and inspect").closest("form"));
  expect(await screen.findByRole("alert")).toHaveTextContent("APK signature rejected.");
  expect(request).toHaveBeenCalledWith(expect.stringContaining("/apk?expected_revision=1"),expect.objectContaining({method:"PUT",body:file,onUploadProgress:expect.any(Function)}));
});

it("shows failed requests without inventing records",async()=>{
  page(<PublishingList mode="content" kind="faq"/>,vi.fn().mockRejectedValue(new Error("Access denied.")));
  expect(await screen.findByRole("alert")).toHaveTextContent("Access denied.");
});

it("creates a release draft with validated numeric version code",async()=>{
  const request = vi.fn().mockRejectedValue(new Error("Duplicate version."));
  page(<CreatePublishing mode="releases"/>,request);
  fireEvent.change(screen.getByLabelText("Version name"),{target:{value:"1.0.0"}});
  fireEvent.change(screen.getByLabelText("Version code"),{target:{value:"10"}});
  fireEvent.change(screen.getByLabelText("Android package identifier"),{target:{value:"org.smartfood.app"}});
  fireEvent.change(screen.getByLabelText("Release notes"),{target:{value:"Synthetic test"}});
  fireEvent.click(screen.getByText("Save draft"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Duplicate version.");
  expect(request).toHaveBeenCalledWith("/admin/publishing/releases",expect.objectContaining({method:"POST",body:expect.objectContaining({version_code:10})}));
});
