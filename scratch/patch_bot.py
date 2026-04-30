import os

path = 'C:/Users/jejco/Desktop/Agente Consultor Railway/AgenteConsultor/src/bot.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
skip = False
for line in lines:
    if 'chat_history = get_chat_history(user_id, limit=10, instance_id=instance_id)' in line:
        new_lines.append(line.replace('limit=10', 'limit=50'))
        continue
    
    if "if chat_history != \"Sem hist" in line and "rico anterior" in line:
        new_lines.append(line)
        skip = True
        continue
        
    if skip:
        if "messages.append(HumanMessage(content=user_query))" in line:
            skip = False
            # Insert the new code here
            new_lines.append("            for line in chat_history.split('\\n'):\n")
            new_lines.append("                if \"] Usuário:\" in line or \"] Usurio:\" in line or \"] Usu\\ufffdrio:\" in line:\n")
            new_lines.append("                    try:\n")
            new_lines.append("                        parts = line.split(\"] Usuário:\") if \"] Usuário:\" in line else (line.split(\"] Usurio:\") if \"] Usurio:\" in line else line.split(\"] Usu\\ufffdrio:\"))\n")
            new_lines.append("                        if len(parts) > 1: messages.append(HumanMessage(content=parts[1].strip()))\n")
            new_lines.append("                    except: pass\n")
            new_lines.append("                elif \"] Jota:\" in line or \"] JOTA:\" in line:\n")
            new_lines.append("                    try:\n")
            new_lines.append("                        parts = line.split(\"] Jota:\") if \"] Jota:\" in line else line.split(\"] JOTA:\")\n")
            new_lines.append("                        if len(parts) > 1: messages.append(AIMessage(content=parts[1].strip()))\n")
            new_lines.append("                    except: pass\n")
            new_lines.append("        \n")
            new_lines.append(line)
        continue
        
    new_lines.append(line)

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print('bot.py patched successfully')
