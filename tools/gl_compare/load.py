import json,pickle
T='/root/.claude/projects/-home-user-bankstatementauto/19ea7dc3-8c7a-56e1-97c6-de39c5c6971b/tool-results/'
def load(files, starts):
    rows={}
    for f,s in zip(files,starts):
        v=json.load(open(T+f)).get('values',[])
        for i,r in enumerate(v):
            rows[s+i]=r
    return rows
new=load(['mcp-Google_Sheets-get_values-1796972208008-5yl5dh.txt','mcp-Google_Sheets-get_values-1796972209579-wxad0e.txt','toolu_01B8DxJe2VSWggLnYbAssf4K.txt'],[1,6001,12001])
old=load(['mcp-Google_Sheets-get_values-1796972212895-h5vhs4.txt','mcp-Google_Sheets-get_values-1796972213873-b5h93e.txt'],[1,6001])
pickle.dump((new,old),open('data.pkl','wb'))
print(len(new),max(new),len(old),max(old))
