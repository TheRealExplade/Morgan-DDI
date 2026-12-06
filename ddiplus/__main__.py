import sys

if len(sys.argv) > 1 and sys.argv[1] == "report":
    from .cli import main
    main(sys.argv[2:])
else:
    from .app import main
    main()
