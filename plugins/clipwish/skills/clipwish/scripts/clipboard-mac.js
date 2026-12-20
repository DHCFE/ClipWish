// Run with osascript -l JavaScript. One pasteboard item per file.
ObjC.import('AppKit')
function run(paths) {
    const board=$.NSPasteboard.generalPasteboard
    const items=$.NSMutableArray.alloc.init
    const urls=[]
    for (const path of paths) {
        const url=$.NSURL.fileURLWithPath(path)
        const item=$.NSPasteboardItem.alloc.init
        const str=url.absoluteString
        if (!item.setStringForType(str,'public.file-url')) throw Error('无法设置文件类型')
        urls.push(ObjC.unwrap(str))
        const ext=path.split('.').pop().toLowerCase()
        const type=({jpg:'public.jpeg',jpeg:'public.jpeg',png:'public.png'})[ext]
        if (type && paths.length===1) {
            const bytes=$.NSData.dataWithContentsOfFile(path)
            if (bytes.length>0 && bytes.length<=20*1024*1024) item.setDataForType(bytes,type)
        }
        items.addObject(item)
    }
    if(!paths.length) throw Error('没有文件')
    board.clearContents
    if(!board.writeObjects(items)) throw Error('剪贴板写入失败')
    const check=board.pasteboardItems
    if(Number(check.count)!==urls.length) throw Error('剪贴板文件数量不符')
    for (let i=0;i<urls.length;i++){
        const actual=ObjC.unwrap(check.objectAtIndex(i).stringForType('public.file-url'))
        if(actual!==urls[i]) throw Error('剪贴板文件不符')
    }
    return String(check.count)
}
