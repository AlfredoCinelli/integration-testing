from integration_testing import main


def test_main_prints_greeting(capsys) -> None:
    main()

    assert capsys.readouterr().out == "Hello from integration-testing!\n"
