from edgekit.schemas import write_schemas

for written in write_schemas():
    print(f"wrote {written}")
